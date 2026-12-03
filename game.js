(() => {
  "use strict";

  const STORAGE_KEY = "petal-picker-journal-v1";
  const flowers = [
    {
      id: "daisy", name: "Common daisy", short: "Daisy", latin: "Bellis perennis", kind: "REAL FLOWER",
      petals: 12, color: "#fffdf4", shade: "#f2ead4", center: "#e6b84d", leaf: "#82966b", accent: "#d7cba8",
      fact: "A daisy’s sunny center is actually a whole crowd of tiny flowers. The white “petals” around it are individual ray florets.",
      note: "Each little face is a gathering of flowers."
    },
    {
      id: "poppy", name: "California poppy", short: "Poppy", latin: "Eschscholzia californica", kind: "REAL FLOWER",
      petals: 8, color: "#ee945d", shade: "#d66c48", center: "#684c36", leaf: "#708866", accent: "#f4bd79",
      fact: "California poppies open in sunshine and often close at night or on cloudy days. Their silky petals are so delicate they seem painted.",
      note: "A sunshine-loving, silky-petaled Californian."
    },
    {
      id: "cosmos", name: "Garden cosmos", short: "Cosmos", latin: "Cosmos bipinnatus", kind: "REAL FLOWER",
      petals: 9, color: "#d98b9e", shade: "#b96682", center: "#e2b64e", leaf: "#758a68", accent: "#efbdc3",
      fact: "Cosmos flowers are native to Mexico. Their feathery leaves and open blooms make them a favorite visitor for butterflies.",
      note: "A butterfly favorite with feathery leaves."
    },
    {
      id: "bluebell", name: "Bluebell", short: "Bluebell", latin: "Hyacinthoides non-scripta", kind: "REAL FLOWER",
      petals: 6, color: "#8998cc", shade: "#6875ac", center: "#e3c875", leaf: "#6f8c6d", accent: "#b6bee0",
      fact: "Bluebells often carpet shady woodland floors in spring. Their drooping, bell-shaped flowers carry a light, sweet scent.",
      note: "A little bell from the springtime woods."
    },
    {
      id: "moonmilk", name: "Moonmilk bell", short: "Moonmilk", latin: "Lactiflora lunaris", kind: "IMAGINARY",
      petals: 10, color: "#b8a8d3", shade: "#8979ae", center: "#f0dba0", leaf: "#788b73", accent: "#ded5eb",
      fact: "A storybook bloom said to open only beneath a full moon. Its pearly petals are believed to hold a drop of cool moonlight.",
      note: "A moonlit bloom from the story garden."
    },
    {
      id: "sunspun", name: "Sunspun", short: "Sunspun", latin: "Heliothread aurea", kind: "IMAGINARY",
      petals: 14, color: "#edc263", shade: "#d89148", center: "#a66c3f", leaf: "#84916a", accent: "#f6dc8f",
      fact: "Legend says these golden petals turn slowly toward the warmest patch of afternoon light, like tiny woven sunbeams.",
      note: "Golden threads that follow the afternoon sun."
    }
  ];

  const picker = document.querySelector("#flower-picker");
  const nameNode = document.querySelector("#flower-name");
  const latinNode = document.querySelector("#flower-latin");
  const kindNode = document.querySelector("#flower-kind");
  const countNode = document.querySelector("#flower-count");
  const factNode = document.querySelector("#flower-fact");
  const artNode = document.querySelector("#flower-art");
  const journalNode = document.querySelector("#journal-list");
  const totalNode = document.querySelector("#total-count");
  const progressNode = document.querySelector("#flower-progress");
  const statusNode = document.querySelector("#game-status");
  let activeFlowerId = flowers[0].id;
  let journal = loadJournal();

  function emptyJournal() {
    return Object.fromEntries(flowers.map(flower => [flower.id, []]));
  }

  function loadJournal() {
    const empty = emptyJournal();
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
      for (const flower of flowers) {
        const savedPetals = saved && Array.isArray(saved[flower.id]) ? saved[flower.id] : [];
        empty[flower.id] = [...new Set(savedPetals.filter(index =>
          Number.isInteger(index) && index >= 0 && index < flower.petals
        ))];
      }
    } catch {
      // Private browsing or disabled storage still allows an in-memory game.
    }
    return empty;
  }

  function saveJournal() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(journal));
    } catch {
      // Keep the current session playable if the browser cannot write storage.
    }
  }

  function makeFlowerButtons() {
    picker.innerHTML = flowers.map(flower => `
      <button class="flower-choice" type="button" data-flower="${flower.id}" aria-pressed="false">
        <span class="choice-mark" style="color:${flower.color}" aria-hidden="true">✿</span>${flower.short}
      </button>
    `).join("");
    picker.addEventListener("click", event => {
      const button = event.target.closest("[data-flower]");
      if (button) selectFlower(button.dataset.flower);
    });
  }

  function escapeAttribute(value) {
    return String(value).replace(/[&<>"']/g, char => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[char]);
  }

  function flowerSvg(flower) {
    const cx = 180;
    const cy = 168;
    const picked = new Set(journal[flower.id]);
    const petals = Array.from({ length: flower.petals }, (_, index) => {
      const angle = (360 / flower.petals) * index;
      const bend = index % 2 === 0 ? 1 : -1;
      const isPicked = picked.has(index);
      return `<g class="petal${isPicked ? " picked" : ""}" data-petal="${index}" role="button"
        tabindex="${isPicked ? "-1" : "0"}" aria-label="Pick petal ${index + 1} of ${flower.petals}"
        aria-disabled="${isPicked}" transform="rotate(${angle} ${cx} ${cy})">
        <path class="petal-shape" fill="${flower.color}" d="M ${cx} ${cy - 28}
          C ${cx + 31 * bend} ${cy - 49}, ${cx + 43 * bend} ${cy - 104}, ${cx + 2 * bend} ${cy - 144}
          C ${cx - 35 * bend} ${cy - 112}, ${cx - 31 * bend} ${cy - 62}, ${cx} ${cy - 28} Z"/>
        <path class="petal-vein" d="M ${cx} ${cy - 39} Q ${cx + bend * 4} ${cy - 88} ${cx + bend} ${cy - 132}"/>
        <path class="petal-detail" d="M ${cx - 9} ${cy - 62} Q ${cx - 12 + bend * 4} ${cy - 91} ${cx - 5} ${cy - 108}"/>
      </g>`;
    }).join("");

    const seeds = Array.from({ length: 18 }, (_, index) => {
      const angle = index * 2.399;
      const radius = 7 + (index % 4) * 3.1;
      const x = cx + Math.cos(angle) * radius;
      const y = cy + Math.sin(angle) * radius;
      return `<circle class="seed" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${index % 3 === 0 ? 1.7 : 1.15}"/>`;
    }).join("");

    const title = escapeAttribute(`${flower.name}, illustrated flower with ${flower.petals - picked.size} petals remaining`);
    return `<svg viewBox="0 0 360 310" role="img" aria-label="${title}" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <radialGradient id="center-${flower.id}" cx="38%" cy="32%">
          <stop offset="0" stop-color="${flower.accent}"/><stop offset="1" stop-color="${flower.center}"/>
        </radialGradient>
      </defs>
      <path class="stem" d="M180 174 C176 217 188 252 180 299"/>
      <path class="leaf" d="M181 238 C143 206 118 214 125 230 C136 251 163 249 181 238Z"/>
      <path class="leaf-vein" d="M132 226 Q156 229 177 238"/>
      <path class="leaf" d="M182 264 C210 232 236 237 231 252 C224 270 202 276 182 264Z"/>
      <path class="leaf-vein" d="M225 248 Q205 254 185 263"/>
      ${petals}
      <circle class="flower-center" cx="${cx}" cy="${cy}" r="24" fill="url(#center-${flower.id})"/>
      ${seeds}
      <path d="M ${cx - 13} ${cy + 14} Q ${cx} ${cy + 20} ${cx + 14} ${cy + 13}" fill="none" stroke="rgba(255,248,218,.6)" stroke-width="1.4" stroke-linecap="round"/>
    </svg>`;
  }

  function selectFlower(id) {
    if (!flowers.some(flower => flower.id === id)) return;
    activeFlowerId = id;
    render();
  }

  function collectPetal(index) {
    const flower = flowers.find(item => item.id === activeFlowerId);
    const collected = journal[flower.id];
    if (collected.includes(index)) return;
    collected.push(index);
    saveJournal();
    render();
    const remaining = flower.petals - collected.length;
    statusNode.textContent = remaining
      ? `You gathered a petal from the ${flower.name}. ${remaining} ${remaining === 1 ? "petal" : "petals"} left.`
      : `You gathered the last petal from the ${flower.name}. Lovely work.`;
  }

  function renderFlowerArt(flower) {
    artNode.innerHTML = flowerSvg(flower);
    artNode.querySelectorAll(".petal:not(.picked)").forEach(petal => {
      const pick = () => collectPetal(Number(petal.dataset.petal));
      petal.addEventListener("click", pick);
      petal.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          pick();
        }
      });
    });
  }

  function renderJournal() {
    const total = flowers.reduce((sum, flower) => sum + journal[flower.id].length, 0);
    const completed = flowers.filter(flower => journal[flower.id].length === flower.petals).length;
    totalNode.textContent = String(total);
    progressNode.textContent = completed
      ? `${completed} of ${flowers.length} flowers gathered`
      : total ? `${flowers.length} flowers in your patch` : "A fresh page awaits";

    if (total === 0) {
      journalNode.innerHTML = `<div class="empty-journal">Your first petal is waiting<br>somewhere in the patch.</div>`;
      return;
    }

    journalNode.innerHTML = flowers.map(flower => {
      const count = journal[flower.id].length;
      const marks = Array.from({ length: flower.petals }, (_, index) =>
        `<span class="entry-mark${journal[flower.id].includes(index) ? " found" : ""}" ${journal[flower.id].includes(index) ? `style="--mark-color:${flower.shade}"` : ""}></span>`
      ).join("");
      return `<div class="journal-entry">
        <span class="entry-flower" style="background:${flower.accent}35;color:${flower.shade}" aria-hidden="true">✿</span>
        <div class="entry-copy"><div class="entry-name">${flower.name}</div><div class="entry-marks" aria-label="${count} of ${flower.petals} petals">${marks}</div></div>
        <span class="entry-count">${count}/${flower.petals}</span>
      </div>`;
    }).join("");
  }

  function render() {
    const flower = flowers.find(item => item.id === activeFlowerId);
    const pickedCount = journal[flower.id].length;
    document.querySelectorAll(".flower-choice").forEach(button => {
      button.setAttribute("aria-pressed", String(button.dataset.flower === flower.id));
    });
    nameNode.textContent = flower.name;
    latinNode.textContent = flower.latin;
    kindNode.textContent = flower.kind;
    factNode.textContent = flower.fact;
    countNode.textContent = pickedCount === flower.petals
      ? "Bloom gathered"
      : `${pickedCount} / ${flower.petals} petals`;
    renderFlowerArt(flower);
    renderJournal();
  }

  document.querySelector("#reset-journal").addEventListener("click", () => {
    journal = emptyJournal();
    saveJournal();
    statusNode.textContent = "Your journal is fresh and ready for new finds.";
    render();
  });

  makeFlowerButtons();
  render();
})();

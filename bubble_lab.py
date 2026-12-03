import csv
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np


EXAMPLE_SCALE = 5.0 / 250


@dataclass(frozen=True)
class VideoOutputPaths:
    video: Path
    calibration: Path
    trajectory: Path
    position_plot: Path
    position_plot_log: Path
    velocity_plot: Path
    velocity_plot_log: Path
    transient_velocity_plot: Path
    summary: Path


def video_output_paths(video_path):
    video = Path(video_path).expanduser().resolve()
    output_dir = Path.cwd()
    stem = video.stem
    return VideoOutputPaths(
        video=video,
        calibration=output_dir / f"{stem}_calibration.json",
        trajectory=output_dir / f"{stem}_bubble_trajectory.csv",
        position_plot=output_dir / f"{stem}_position_vs_time.png",
        position_plot_log=output_dir / f"{stem}_position_vs_time_log.png",
        velocity_plot=output_dir / f"{stem}_velocity_vs_time.png",
        velocity_plot_log=output_dir / f"{stem}_velocity_vs_time_log.png",
        transient_velocity_plot=output_dir / f"{stem}_transient_velocity.png",
        summary=output_dir / f"{stem}_summary.txt",
    )


def pixel_distance(point_a, point_b):
    return float(np.linalg.norm(np.asarray(point_a) - np.asarray(point_b)))


def vertical_position(y0, y, scale):
    return (y0 - y) * scale


def elapsed_time(frame_index, first_frame, fps):
    return (frame_index - first_frame) / fps


def calculate_velocities(trajectory):
    if len(trajectory) < 2:
        raise ValueError("At least two tracked positions are needed for velocity.")
    times = np.array([point["time_s"] for point in trajectory], dtype=float)
    heights_cm = np.array(
        [point["position_cm"] for point in trajectory], dtype=float
    )
    time_steps = np.diff(times)
    if (
        np.any(~np.isfinite(times))
        or np.any(~np.isfinite(heights_cm))
        or np.any(time_steps <= 0)
    ):
        raise ValueError(
            "Tracked times/heights must be finite, and times strictly increasing."
        )
    velocity_times = (times[:-1] + times[1:]) / 2
    velocities_cm_s = np.diff(heights_cm) / time_steps
    if np.any(~np.isfinite(velocities_cm_s)):
        raise ValueError("Calculated velocities must be finite.")
    return velocity_times, velocities_cm_s


def theoretical_terminal_velocity(radius_m, liquid_density, gas_density, viscosity):
    values = [radius_m, liquid_density, gas_density, viscosity]
    if not np.all(np.isfinite(values)):
        raise ValueError("Radius, densities, and reference viscosity must be finite.")
    if radius_m <= 0 or liquid_density <= gas_density or gas_density <= 0:
        raise ValueError("Radius and densities must be positive, with liquid denser than gas.")
    if viscosity <= 0:
        raise ValueError("Reference dynamic viscosity must be positive.")
    return 2 * radius_m**2 * (liquid_density - gas_density) * 9.81 / (9 * viscosity)


def calculate_viscosity(radius_m, liquid_density, gas_density, velocity_m_s):
    if not np.all(
        np.isfinite([radius_m, liquid_density, gas_density, velocity_m_s])
    ):
        raise ValueError("Radius, densities, and terminal velocity must be finite.")
    if liquid_density <= gas_density:
        raise ValueError("Liquid density must be greater than air density.")
    if liquid_density <= 0 or gas_density <= 0:
        raise ValueError("Liquid and air densities must be positive.")
    if radius_m <= 0 or velocity_m_s <= 0:
        raise ValueError("Radius and terminal velocity must be positive.")
    return (
        2
        * radius_m**2
        * (liquid_density - gas_density)
        * 9.81
        / (9 * velocity_m_s)
    )


def calculate_transient_velocity(
    radius_m, liquid_density, gas_density, terminal_velocity_m_s, viscosity
):
    values = [radius_m, liquid_density, gas_density, terminal_velocity_m_s, viscosity]
    if not np.all(np.isfinite(values)) or any(value <= 0 for value in values):
        raise ValueError("Transient velocity inputs must be positive finite values.")
    tau = 2 * radius_m**2 * (gas_density + 0.5 * liquid_density) / (9 * viscosity)
    times = np.linspace(0, 5 * tau, 200)
    velocities = terminal_velocity_m_s * (1 - np.exp(-times / tau))
    return tau, times, velocities


def read_float(prompt, label, default=None):
    while True:
        text = input(prompt).strip()
        if not text and default is not None:
            return default
        if text.count(",") == 1 and "." not in text:
            text = text.replace(",", ".")
        try:
            return float(text)
        except ValueError:
            print(f"Enter {label} as a number only, for example 998.2 (no units).")


def read_positive_float(prompt, label):
    while True:
        value = read_float(prompt, label)
        if np.isfinite(value) and value > 0:
            return value
        print(f"{label.capitalize()} must be a positive finite value.")


def prompt_frame_step():
    while True:
        text = input("Tracking frame step N (positive integer): ").strip()
        try:
            frame_step = int(text)
        except ValueError:
            print("Enter N as a positive whole number.")
            continue
        if frame_step > 0:
            return frame_step
        print("N must be a positive integer.")


def prompt_velocity_window(velocity_times, velocities_cm_s):
    if (
        len(velocity_times) != len(velocities_cm_s)
        or np.any(~np.isfinite(velocity_times))
        or np.any(~np.isfinite(velocities_cm_s))
    ):
        raise ValueError("Velocity times and values must be finite and aligned.")
    if len(velocity_times) < 2:
        raise ValueError(
            "At least three tracked positions are needed for velocity uncertainty."
        )
    time_min = float(np.min(velocity_times))
    time_max = float(np.max(velocity_times))
    while True:
        start = read_float(
            f"Steady-state start time t_start (s) [{time_min:g}]: ",
            "start time",
            default=time_min,
        )
        end = read_float(
            f"Steady-state end time t_end (s) [{time_max:g}]: ",
            "end time",
            default=time_max,
        )
        if not np.isfinite(start) or not np.isfinite(end) or start >= end:
            print("Enter a finite time window with t_end greater than t_start.")
            continue
        selected = (velocity_times >= start) & (velocity_times <= end)
        if np.count_nonzero(selected) < 2:
            print("The window must include at least two velocity measurements.")
            continue
        selected_velocities = velocities_cm_s[selected]
        mean_velocity = float(np.mean(selected_velocities))
        if not np.isfinite(mean_velocity) or mean_velocity <= 0:
            print("The selected window must have a positive mean rising velocity.")
            continue
        return (
            start,
            end,
            mean_velocity,
            float(np.std(selected_velocities, ddof=1)),
        )


def calculate_viscosity_uncertainty(
    viscosity, mean_radius_m, sigma_radius_m, mean_velocity_m_s, sigma_velocity_m_s
):
    return viscosity * np.sqrt(
        (2 * sigma_radius_m / mean_radius_m) ** 2
        + (sigma_velocity_m_s / mean_velocity_m_s) ** 2
    )


def save_summary(output_path, summary):
    with output_path.open("w", encoding="utf-8") as summary_file:
        summary_file.write(summary)


def calculate_liquid_density(empty_mass_g, full_mass_g, volume_ml):
    if not np.all(np.isfinite([empty_mass_g, full_mass_g, volume_ml])):
        raise ValueError("Syringe masses and liquid volume must be finite.")
    if volume_ml <= 0:
        raise ValueError("Liquid volume must be greater than zero.")
    if full_mass_g <= empty_mass_g:
        raise ValueError("Full syringe mass must be greater than empty syringe mass.")
    liquid_mass_g = full_mass_g - empty_mass_g
    density_g_cm3 = liquid_mass_g / volume_ml
    return liquid_mass_g, density_g_cm3, density_g_cm3 * 1000


def prompt_densities():
    gas_density = 1.20
    while True:
        empty_mass_g = read_float("Empty syringe mass (g): ", "empty syringe mass")
        full_mass_g = read_float(
            "Syringe mass with liquid (g): ", "full syringe mass"
        )
        volume_ml = read_float(
            "Volume of liquid drawn into syringe (ml): ", "liquid volume"
        )
        try:
            liquid_mass_g, density_g_cm3, liquid_density = calculate_liquid_density(
                empty_mass_g, full_mass_g, volume_ml
            )
        except ValueError as error:
            print(error)
            continue
        if liquid_density > gas_density:
            break
        print(
            "Calculated liquid density must be greater than the default air "
            "density (1.20 kg/m^3). Please recheck the measurements."
        )

    print(f"Liquid mass: {liquid_mass_g:.4f} g")
    print(f"Liquid density: {density_g_cm3:.4f} g/cm^3")
    print(f"Liquid density rho_l: {liquid_density:.2f} kg/m^3")
    print(f"Using default air density rho_g: {gas_density:.2f} kg/m^3")
    return liquid_density, gas_density


def save_calibration(calibration, output_paths):
    calibration["video_path"] = str(output_paths.video)
    with output_paths.calibration.open("w", encoding="utf-8") as calibration_file:
        json.dump(calibration, calibration_file, indent=2)


def load_calibration(output_paths):
    with output_paths.calibration.open(encoding="utf-8") as calibration_file:
        calibration = json.load(calibration_file)
    saved_video_path = calibration.get("video_path")
    if saved_video_path and Path(saved_video_path).resolve() != output_paths.video:
        raise ValueError("Saved calibration belongs to a different video.")
    scale = float(calibration["cm_per_pixel"])
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Saved calibration must contain a positive finite scale.")
    calibration["cm_per_pixel"] = scale
    if calibration.get("known_length_cm") is not None:
        calibration["known_length_cm"] = float(calibration["known_length_cm"])
        if (
            not np.isfinite(calibration["known_length_cm"])
            or calibration["known_length_cm"] <= 0
        ):
            raise ValueError("Saved ruler length must be a positive finite number.")
    return calibration


def toolbar_is_active(figure):
    toolbar = getattr(figure.canvas, "toolbar", None)
    return toolbar is not None and bool(toolbar.mode)


def show_figure(figure):
    try:
        plt.show(block=True)
    finally:
        plt.close(figure)


def close_figure_later(figure):
    get_tk_widget = getattr(figure.canvas, "get_tk_widget", None)
    if get_tk_widget is None:
        plt.close(figure)
    else:
        get_tk_widget().after_idle(lambda: plt.close(figure))


def select_calibration_points(frame):
    figure, axis = plt.subplots()
    axis.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    axis.set_title(
        "Use toolbar Zoom and drag to zoom (not measured); "
        "click ruler endpoints, then press Enter"
    )
    points = []
    def on_click(event):
        if (
            event.inaxes != axis
            or event.button != 1
            or event.xdata is None
            or event.ydata is None
            or toolbar_is_active(figure)
            or len(points) == 2
        ):
            return
        point = (event.xdata, event.ydata)
        points.append(point)
        axis.plot(*point, "r+", markersize=12)
        figure.canvas.draw()

    def on_key(event):
        if event.key == "enter":
            if len(points) == 2:
                close_figure_later(figure)
            else:
                axis.set_title("Click two ruler endpoints, then press Enter")
                figure.canvas.draw()
        elif event.key == "escape":
            close_figure_later(figure)

    print(
        "In the calibration window, toolbar Zoom gestures are ignored as points. "
        "Click the two ruler endpoints and press Enter."
    )
    figure.canvas.mpl_connect("button_press_event", on_click)
    figure.canvas.mpl_connect("key_press_event", on_key)
    show_figure(figure)
    if len(points) != 2:
        raise ValueError("Calibration needs exactly two endpoint clicks.")
    return points


def calibrate(first_frame, known_length_cm, output_paths):
    points = select_calibration_points(first_frame)
    ruler_pixels = pixel_distance(points[0], points[1])
    if ruler_pixels <= 0:
        raise ValueError("The calibration endpoints must be different.")
    scale = known_length_cm / ruler_pixels
    calibration = {
        "cm_per_pixel": scale,
        "known_length_cm": known_length_cm,
        "ruler_pixels": ruler_pixels,
    }
    save_calibration(calibration, output_paths)
    return calibration


def load_bubble_measurements(calibration):
    saved = calibration.get("bubble_measurements")
    if saved is None:
        return None
    if not isinstance(saved, list) or len(saved) != 5:
        raise ValueError("Saved calibration must contain five bubble measurements.")
    measurements = []
    for measurement in saved:
        frame = int(measurement["frame"])
        diameter = float(measurement["diameter_px"])
        radius = float(measurement["radius_cm"])
        if (
            frame < 0
            or not np.all(np.isfinite([diameter, radius]))
            or diameter <= 0
            or radius <= 0
        ):
            raise ValueError("Saved bubble measurements must contain valid values.")
        measurements.append((frame, diameter))
    return measurements


def save_bubble_measurements(calibration, measurements, output_paths):
    scale = calibration["cm_per_pixel"]
    radii_cm = np.array([diameter * scale / 2 for _, diameter in measurements])
    calibration["bubble_measurements"] = [
        {
            "frame": int(frame),
            "diameter_px": float(diameter),
            "radius_cm": float(radius),
        }
        for (frame, diameter), radius in zip(measurements, radii_cm)
    ]
    calibration["mean_radius_cm"] = float(np.mean(radii_cm))
    calibration["sigma_radius_cm"] = float(np.std(radii_cm, ddof=1))
    save_calibration(calibration, output_paths)


def measure_diameters(video):
    total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames < 5:
        raise ValueError("The video must contain at least five frames.")

    frame_index = 0
    points = []
    marks = []
    measurements = []
    measured_frames = set()

    success, frame = video.read()
    if not success:
        raise ValueError("Could not read the first video frame.")

    figure, axis = plt.subplots()
    image = axis.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    axis.set_title(
        "Frame 0 | Click two bubble edges, Enter to record; "
        "Right/N and Left/P step frames; toolbar zoom is ignored"
    )

    def clear_marks():
        points.clear()
        while marks:
            marks.pop().remove()

    def show_frame():
        video.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        success, next_frame = video.read()
        if not success:
            axis.set_title("Could not read this frame")
            figure.canvas.draw()
            return
        image.set_data(cv2.cvtColor(next_frame, cv2.COLOR_BGR2RGB))
        clear_marks()
        axis.set_title(
            f"Frame {frame_index} | Click two bubble edges, Enter to record; "
            "Right/N and Left/P step frames; toolbar zoom is ignored"
        )
        figure.canvas.draw()

    def on_click(event):
        if event.inaxes != axis or event.button != 1:
            return
        if toolbar_is_active(figure):
            return
        if event.xdata is None or event.ydata is None or len(points) == 2:
            return
        point = (event.xdata, event.ydata)
        points.append(point)
        (mark,) = axis.plot(*point, "r+", markersize=12)
        marks.append(mark)
        figure.canvas.draw()

    def on_key(event):
        nonlocal frame_index
        if event.key in ("right", "n"):
            if frame_index < total_frames - 1:
                frame_index += 1
                show_frame()
        elif event.key in ("left", "p"):
            if frame_index > 0:
                frame_index -= 1
                show_frame()
        elif event.key == "enter":
            if len(points) != 2:
                axis.set_title("Click exactly two bubble edges before pressing Enter")
            elif frame_index in measured_frames:
                axis.set_title("Already measured this frame; step to a different frame")
            else:
                diameter = pixel_distance(points[0], points[1])
                if diameter <= 0:
                    axis.set_title("The two edge clicks must be different")
                else:
                    measurements.append((frame_index, diameter))
                    measured_frames.add(frame_index)
                    clear_marks()
                    if len(measurements) == 5:
                        close_figure_later(figure)
                    else:
                        axis.set_title(
                            f"Recorded {len(measurements)}/5 | Step to a different "
                            "frame, click two bubble edges, then press Enter"
                        )
            if plt.fignum_exists(figure.number):
                figure.canvas.draw()

    figure.canvas.mpl_connect("button_press_event", on_click)
    figure.canvas.mpl_connect("key_press_event", on_key)
    show_figure(figure)

    if len(measurements) != 5:
        raise RuntimeError("Measurement window closed before five frames were measured.")
    video.set(cv2.CAP_PROP_POS_FRAMES, 0)
    return measurements


def track_bubble(video, scale, fps, frame_step):
    total_frames = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
    frame_index = 0
    trajectory = []
    marks = []
    initial_y = None
    initial_x = None
    first_frame = None
    guide_line = None
    measured_frames = set()
    read_error = False

    video.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    success, frame = video.read()
    if not success:
        raise ValueError("Could not read the first video frame for tracking.")

    figure, axis = plt.subplots()
    image = axis.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

    def show_frame():
        nonlocal read_error
        video.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
        success, next_frame = video.read()
        if not success:
            read_error = True
            close_figure_later(figure)
            return
        image.set_data(cv2.cvtColor(next_frame, cv2.COLOR_BGR2RGB))
        while marks:
            marks.pop().remove()
        if frame_index in measured_frames:
            axis.set_title(
                f"Frame {frame_index} already recorded | N/Right skips; "
                "U/Backspace undoes last point; F finishes"
            )
        elif initial_y is None:
            axis.set_title(
                f"Frame {frame_index} | Click initial center for origin; "
                "N/Right skips; F finishes"
            )
        else:
            axis.set_title(
                f"Frame {frame_index} | Click bubble center; guide x="
                f"{initial_x:.1f}px; N/Right skips; U/Backspace undoes; F finishes"
            )
        figure.canvas.draw()

    axis.set_title(
        "Frame 0 | Click initial center for origin; N/Right skips this frame; "
        "toolbar zoom is ignored"
    )

    def on_click(event):
        nonlocal first_frame, frame_index, guide_line, initial_x, initial_y
        if (
            event.inaxes != axis
            or event.button != 1
            or toolbar_is_active(figure)
            or event.xdata is None
            or event.ydata is None
        ):
            return
        if frame_index in measured_frames:
            axis.set_title(
                f"Frame {frame_index} already recorded | N/Right skips; "
                "U/Backspace undoes last point"
            )
            figure.canvas.draw()
            return
        x_pixel = float(event.xdata)
        y_pixel = float(event.ydata)
        if initial_y is None:
            first_frame = frame_index
            initial_y = y_pixel
            initial_x = x_pixel
            guide_line = axis.axvline(
                initial_x, color="yellow", linestyle="--", label="Initial x"
            )
        trajectory.append(
            {
                "frame": frame_index,
                "time_s": elapsed_time(frame_index, first_frame, fps),
                "y_pixels": y_pixel,
                "position_cm": vertical_position(initial_y, y_pixel, scale),
            }
        )
        measured_frames.add(frame_index)
        (mark,) = axis.plot(x_pixel, y_pixel, "r+", markersize=12)
        marks.append(mark)
        next_index = frame_index + frame_step
        if next_index < total_frames:
            frame_index = next_index
            show_frame()
        else:
            axis.set_title(
                f"Frame {frame_index} recorded (end of video) | "
                "U/Backspace undoes; F finishes"
            )
            figure.canvas.draw()

    def on_key(event):
        nonlocal first_frame, frame_index, guide_line, initial_x, initial_y
        if event.key in ("f", "escape"):
            close_figure_later(figure)
        elif event.key in ("n", "right"):
            next_index = frame_index + frame_step
            if next_index < total_frames:
                frame_index = next_index
                show_frame()
            else:
                axis.set_title(
                    f"Frame {frame_index} is at/end of video | "
                    "U/Backspace undoes; F finishes"
                )
                figure.canvas.draw()
        elif event.key in ("u", "backspace"):
            if not trajectory:
                axis.set_title("No clicked point to undo")
                figure.canvas.draw()
                return
            last_point = trajectory.pop()
            measured_frames.remove(last_point["frame"])
            frame_index = last_point["frame"]
            if not trajectory:
                initial_y = None
                initial_x = None
                first_frame = None
                if guide_line is not None:
                    guide_line.remove()
                    guide_line = None
            show_frame()

    figure.canvas.mpl_connect("button_press_event", on_click)
    figure.canvas.mpl_connect("key_press_event", on_key)
    show_figure(figure)

    if read_error:
        raise ValueError("Could not read a video frame during tracking.")
    if not trajectory:
        raise RuntimeError("Tracking ended before any bubble centers were recorded.")
    return trajectory


def save_trajectory(trajectory, theoretical_velocity_cm_s, output_paths):
    with output_paths.trajectory.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(
            csv_file, fieldnames=("frame", "time_s", "y_pixels", "position_cm")
        )
        writer.writeheader()
        writer.writerows(trajectory)

    times = [point["time_s"] for point in trajectory]
    positions = [point["position_cm"] for point in trajectory]
    figure, axis = plt.subplots()
    axis.plot(times, positions, marker="o", linestyle="-", label="Experimental")
    axis.plot(
        times,
        theoretical_velocity_cm_s * np.asarray(times),
        linestyle="--",
        label="Theoretical Stokes",
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Position (cm)")
    axis.set_title("Bubble vertical position vs. time")
    axis.legend()
    axis.grid(True)
    figure.savefig(output_paths.position_plot, dpi=150, bbox_inches="tight")
    show_figure(figure)


def save_velocity_plot(
    velocity_times, velocities_cm_s, theoretical_velocity_cm_s, output_paths
):
    figure, axis = plt.subplots()
    axis.plot(
        velocity_times,
        velocities_cm_s,
        marker="o",
        linestyle="-",
        label="Experimental",
    )
    axis.axhline(
        theoretical_velocity_cm_s,
        color="tab:red",
        linestyle="--",
        label="Theoretical Stokes",
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Velocity (cm/s)")
    axis.set_title("Bubble velocity vs. time")
    axis.legend()
    axis.grid(True)
    figure.savefig(output_paths.velocity_plot, dpi=150, bbox_inches="tight")
    show_figure(figure)


def save_log_position_plot(trajectory, theoretical_velocity_cm_s, output_paths):
    times = np.asarray([point["time_s"] for point in trajectory], dtype=float)
    positions = np.asarray([point["position_cm"] for point in trajectory], dtype=float)
    theoretical_positions = theoretical_velocity_cm_s * times
    experimental_mask = np.isfinite(times) & np.isfinite(positions) & (positions > 0)
    theoretical_mask = (
        np.isfinite(times)
        & np.isfinite(theoretical_positions)
        & (theoretical_positions > 0)
    )

    figure, axis = plt.subplots()
    axis.plot(
        times[experimental_mask],
        positions[experimental_mask],
        marker="o",
        linestyle="-",
        label="Experimental",
    )
    axis.plot(
        times[theoretical_mask],
        theoretical_positions[theoretical_mask],
        linestyle="--",
        label="Theoretical Stokes",
    )
    axis.set_yscale("log")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Position (cm)")
    axis.set_title("Bubble vertical position vs. time (Log Scale)")
    axis.legend()
    axis.grid(True, which="both")
    figure.savefig(output_paths.position_plot_log, dpi=150, bbox_inches="tight")
    show_figure(figure)


def save_log_velocity_plot(
    velocity_times, velocities_cm_s, theoretical_velocity_cm_s, output_paths
):
    times = np.asarray(velocity_times, dtype=float)
    velocities = np.asarray(velocities_cm_s, dtype=float)
    experimental_mask = np.isfinite(times) & np.isfinite(velocities) & (velocities > 0)

    figure, axis = plt.subplots()
    axis.plot(
        times[experimental_mask],
        velocities[experimental_mask],
        marker="o",
        linestyle="-",
        label="Experimental",
    )
    if np.isfinite(theoretical_velocity_cm_s) and theoretical_velocity_cm_s > 0:
        axis.axhline(
            theoretical_velocity_cm_s,
            color="tab:red",
            linestyle="--",
            label="Theoretical Stokes",
        )
    axis.set_yscale("log")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Velocity (cm/s)")
    axis.set_title("Bubble velocity vs. time (Log Scale)")
    axis.legend()
    axis.grid(True, which="both")
    figure.savefig(output_paths.velocity_plot_log, dpi=150, bbox_inches="tight")
    show_figure(figure)


def save_transient_velocity_plot(
    times, velocities_m_s, terminal_velocity_m_s, output_paths
):
    figure, axis = plt.subplots()
    axis.plot(
        times,
        velocities_m_s,
        color="red",
        label="Transient velocity v(t)",
    )
    axis.axhline(
        terminal_velocity_m_s,
        color="blue",
        linestyle="--",
        label="Measured terminal velocity",
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Velocity (m/s)")
    axis.set_title("Bubble transient velocity")
    axis.legend()
    axis.grid(True)
    figure.savefig(
        output_paths.transient_velocity_plot, dpi=150, bbox_inches="tight"
    )
    show_figure(figure)


def main():
    video_path = input("Video file path: ").strip().strip('"')
    if not video_path:
        raise ValueError("A video file path is required.")
    output_paths = video_output_paths(video_path)
    video_path = str(output_paths.video)

    reuse = input("Reuse saved calibration or recalibrate? [reuse/recalibrate]: ")
    reuse = reuse.strip().lower()
    if reuse not in ("reuse", "recalibrate"):
        raise ValueError("Choose 'reuse' or 'recalibrate'.")

    video = cv2.VideoCapture(video_path)
    if not video.isOpened():
        raise ValueError(f"Could not open video: {video_path}")
    fps = float(video.get(cv2.CAP_PROP_FPS))
    if not np.isfinite(fps) or fps <= 0:
        video.release()
        raise ValueError("The video must report a positive, finite frame rate.")

    try:
        if reuse == "reuse":
            if not output_paths.calibration.is_file():
                raise FileNotFoundError(
                    f"No calibration saved for this video: "
                    f"{output_paths.calibration}. Choose recalibrate."
                )
            calibration = load_calibration(output_paths)
            scale = calibration["cm_per_pixel"]
            known_length_cm = calibration.get("known_length_cm")
            if known_length_cm is None:
                known_length_cm = read_positive_float(
                    "Saved ruler length missing; enter Lcm in cm: ",
                    "ruler length",
                )
                calibration["known_length_cm"] = known_length_cm
                save_calibration(calibration, output_paths)
            print(
                f"Using saved calibration ({known_length_cm:g} cm ruler): "
                f"{output_paths.calibration}"
            )
        else:
            known_length_cm = read_positive_float(
                "Known ruler length Lcm in cm: ", "ruler length"
            )
            video.set(cv2.CAP_PROP_POS_FRAMES, 0)
            success, first_frame = video.read()
            if not success:
                raise ValueError("Could not read the first video frame for calibration.")
            calibration = calibrate(first_frame, known_length_cm, output_paths)
            scale = calibration["cm_per_pixel"]
            video.set(cv2.CAP_PROP_POS_FRAMES, 0)
            print(f"Saved calibration to {output_paths.calibration}")

        if not np.isclose(EXAMPLE_SCALE, 0.020):
            raise RuntimeError("The example calibration check failed.")
        print("Calibration check passed: 5.0 cm / 250 px = 0.020 cm/pixel.")

        measurements = load_bubble_measurements(calibration) if reuse == "reuse" else None
        if measurements is None:
            measurements = measure_diameters(video)
            save_bubble_measurements(calibration, measurements, output_paths)
            print(f"Saved ruler and bubble measurements to {output_paths.calibration}")
        else:
            print("Reusing the five saved bubble-radius measurements.")

        radii_cm = np.array([diameter * scale / 2 for _, diameter in measurements])
        radii_m = radii_cm / 100
        mean_cm = float(np.mean(radii_cm))
        sigma_cm = float(np.std(radii_cm, ddof=1))
        mean_m = mean_cm / 100
        sigma_m = sigma_cm / 100

        print(f"\ns = {scale:.8f} cm/pixel")
        print("Individual radii:")
        for measurement_number, (
            (frame_number, diameter),
            radius_cm,
            radius_m,
        ) in enumerate(zip(measurements, radii_cm, radii_m), start=1):
            print(
                f"  {measurement_number}. frame {frame_number}, "
                f"d = {diameter:.2f} px: R = {radius_cm:.6f} cm "
                f"({radius_m:.8f} m)"
            )
        print(f"R̄ ± σR (sample SD): {mean_cm:.6f} ± {sigma_cm:.6f} cm")
        print(f"R̄ ± σR (sample SD): {mean_m:.8f} ± {sigma_m:.8f} m")

        liquid_density, gas_density = prompt_densities()
        reference_viscosity = read_positive_float(
            "Reference dynamic viscosity mu_ref (Pa·s): ",
            "reference viscosity",
        )
        frame_step = prompt_frame_step()
        verification = [
            {"time_s": 0.0, "position_cm": 0.0},
            {"time_s": 2.0, "position_cm": 4.0},
        ]
        assert np.isclose(calculate_velocities(verification)[1][0], 2.0)
        trajectory = track_bubble(video, scale, fps, frame_step)

        velocity_times, velocities_cm_s = calculate_velocities(trajectory)
        theoretical_velocity_m_s = theoretical_terminal_velocity(
            mean_m, liquid_density, gas_density, reference_viscosity
        )
        theoretical_velocity_cm_s = theoretical_velocity_m_s * 100
        save_trajectory(trajectory, theoretical_velocity_cm_s, output_paths)
        print(f"Saved trajectory table to {output_paths.trajectory}")
        print(f"Saved position plot to {output_paths.position_plot}")
        save_velocity_plot(
            velocity_times,
            velocities_cm_s,
            theoretical_velocity_cm_s,
            output_paths,
        )
        print(f"Saved velocity plot to {output_paths.velocity_plot}")
        t_start, t_end, terminal_velocity_cm_s, sigma_velocity_cm_s = (
            prompt_velocity_window(velocity_times, velocities_cm_s)
        )
        terminal_velocity_m_s = terminal_velocity_cm_s / 100
        sigma_velocity_m_s = sigma_velocity_cm_s / 100
        sigma_radius_m = sigma_cm / 100
        viscosity = calculate_viscosity(
            mean_m, liquid_density, gas_density, terminal_velocity_m_s
        )
        sigma_viscosity = calculate_viscosity_uncertainty(
            viscosity,
            mean_m,
            sigma_radius_m,
            terminal_velocity_m_s,
            sigma_velocity_m_s,
        )
        relative_error_percent = (
            abs(terminal_velocity_m_s - theoretical_velocity_m_s)
            / theoretical_velocity_m_s
            * 100
        )
        reynolds_number = (
            liquid_density * terminal_velocity_m_s * (2 * mean_m)
            / reference_viscosity
        )

        save_log_position_plot(trajectory, theoretical_velocity_cm_s, output_paths)
        print(f"Saved log-scale position plot to {output_paths.position_plot_log}")
        save_log_velocity_plot(
            velocity_times,
            velocities_cm_s,
            theoretical_velocity_cm_s,
            output_paths,
        )
        print(f"Saved log-scale velocity plot to {output_paths.velocity_plot_log}")

        tau, transient_times, transient_velocities = calculate_transient_velocity(
            mean_m,
            liquid_density,
            gas_density,
            terminal_velocity_m_s,
            viscosity,
        )
        save_transient_velocity_plot(
            transient_times,
            transient_velocities,
            terminal_velocity_m_s,
            output_paths,
        )
        print(
            f"Saved transient velocity plot to "
            f"{output_paths.transient_velocity_plot} (tau = {tau:.6g} s)"
        )
        print(
            f"Terminal velocity (mean of selected window {t_start:g}–{t_end:g} s): "
            f"{terminal_velocity_cm_s:.6f} ± {sigma_velocity_cm_s:.6f} cm/s "
            f"({terminal_velocity_m_s:.8f} ± {sigma_velocity_m_s:.8f} m/s)"
        )
        print(
            f"Theoretical Stokes terminal velocity: "
            f"{theoretical_velocity_cm_s:.6f} cm/s "
            f"({theoretical_velocity_m_s:.8f} m/s)"
        )
        print(f"Relative velocity error: {relative_error_percent:.2f}%")
        print(
            f"Experimental dynamic viscosity μ = {viscosity:.8g} ± "
            f"{sigma_viscosity:.8g} Pa·s "
            f"(using mean radius R = {mean_m:.8g} m)"
        )
        print(f"Reynolds number Re = {reynolds_number:.8g}")
        summary = (
            f"Video: {output_paths.video}\n"
            f"Calibration scale s: {scale:.8f} cm/pixel\n"
            f"Mean radius R: {mean_cm:.8f} ± {sigma_cm:.8f} cm "
            f"({mean_m:.10f} ± {sigma_radius_m:.10f} m)\n"
            f"Liquid density rho_l: {liquid_density / 1000:.8f} g/cm^3 "
            f"({liquid_density:.6f} kg/m^3)\n"
            f"Terminal velocity window: {t_start:.6f} to {t_end:.6f} s\n"
            f"Terminal velocity v_t: {terminal_velocity_cm_s:.8f} ± "
            f"{sigma_velocity_cm_s:.8f} cm/s "
            f"({terminal_velocity_m_s:.10f} ± {sigma_velocity_m_s:.10f} m/s)\n"
            f"Theoretical terminal velocity v_t,theo: "
            f"{theoretical_velocity_cm_s:.8f} cm/s "
            f"({theoretical_velocity_m_s:.10f} m/s)\n"
            f"Relative velocity error: {relative_error_percent:.6f}%\n"
            f"Dynamic viscosity mu: {viscosity:.10g} ± "
            f"{sigma_viscosity:.10g} Pa·s\n"
            f"Reynolds number Re: {reynolds_number:.10g}\n"
        )
        save_summary(output_paths.summary, summary)
        print(f"Saved summary to {output_paths.summary}")
    finally:
        video.release()


if __name__ == "__main__":
    main()

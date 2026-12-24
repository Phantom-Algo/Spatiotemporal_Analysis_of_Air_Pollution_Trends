"""Filter the CAQRA archives and produce the Assignment 1 data and figures."""

import argparse
import calendar
import csv
import io
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

import h5py
import matplotlib
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import MaxNLocator

YEARS = range(2013, 2019)
POLLUTANTS = {
    "pm25": "pm25_ug_m3", "pm10": "pm10_ug_m3", "so2": "so2_ug_m3",
    "no2": "no2_ug_m3", "co": "co_mg_m3", "o3": "o3_ug_m3",
}
REGIONS = {
    "BTH": (113, 120, 36, 42),
    "YRD": (116, 122, 28, 34),
    "PRD": (111, 115, 21, 24),
}
COLORS = {"BTH": "#914023", "YRD": "#1d608d", "PRD": "#0c7264"}
ARCHIVES = {
    "month": ("CN-Reanalysis-monthly.zip", "%Y-%m", 84),
    "year": ("CN-Reanalysis-yearly.zip", "%Y", 7),
    "hour": ("CN-Reanalysis20130101-hours00-08.zip", "%Y-%m-%dT%H:00:00+08:00", 9),
}
PM25 = POLLUTANTS["pm25"]


def read_grid(field):
    values = np.asarray(field, dtype=np.float32)
    if values.ndim == 3:
        values = np.squeeze(values, axis=0)
    fill = field.attrs.get("_FillValue")
    if fill is not None:
        values[values == fill.item()] = np.nan
    return values


def frames(raw, kind, counts):
    filename, period_format, expected_size = ARCHIVES[kind]
    if kind == "month":
        expected = {f"{year}-{month:02}" for year in YEARS for month in range(1, 13)}
    elif kind == "year":
        expected = {str(year) for year in YEARS}
    else:
        expected = {f"2013-01-01T{hour:02}:00:00+08:00" for hour in range(9)}

    with ZipFile(raw / filename) as archive:
        entries = sorted(entry for entry in archive.namelist() if entry.endswith(".nc"))
        counts["source_files"] = len(entries)
        if len(entries) != expected_size:
            raise ValueError(f"{filename}: expected {expected_size} NetCDF files, found {len(entries)}")
        for entry in entries:
            stamp = re.search(r"(\d{10})\.nc$", entry)
            if stamp is None:
                raise ValueError(f"Missing time in {entry}")
            period = datetime.strptime(stamp[1], "%Y%m%d%H").strftime(period_format)
            if int(period[:4]) not in YEARS:
                counts["out_of_period_files"] += 1
                continue
            if period not in expected:
                raise ValueError(f"Unexpected or duplicate {kind}: {period}")
            expected.remove(period)
            counts["selected_files"] += 1
            with h5py.File(io.BytesIO(archive.read(entry))) as dataset:
                lon, lat = (read_grid(dataset[name]) for name in ("lon2d", "lat2d"))
                fields = {name: read_grid(dataset[key]) for key, name in POLLUTANTS.items()}
                if lon.shape != (339, 432) or any(
                    values.shape != lon.shape for values in (lat, *fields.values())
                ):
                    raise ValueError(f"Unexpected grid dimensions in {entry}")
                yield period, lon, lat, fields

    if expected:
        raise ValueError(f"Missing {kind} periods: {sorted(expected)}")


def grid_regions(lon, lat):
    valid = np.isfinite(lon) & np.isfinite(lat) & (abs(lon) <= 180) & (abs(lat) <= 90)
    masks = {}
    for name, (left, right, bottom, top) in REGIONS.items():
        masks[name] = valid & (lon >= left) & (lon < right) & (lat >= bottom) & (lat < top)
    return valid, masks


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def prepare(raw, output):
    audit = {"archives": {}, "units": POLLUTANTS, "regions": REGIONS}
    regional = {}
    annual_fields = {}
    grid_reference = None
    for kind in ARCHIVES:
        regional[kind] = []
        counts = Counter({key: 0 for key in (
            "source_files", "selected_files", "out_of_period_files", "grid_rows_before_qc",
            "invalid_coordinates", "outside_regions", "invalid_pollutants", "selected_grid_rows",
        )})
        outfile = output / "grid_month.parquet"
        writer = None
        try:
            for period, lon, lat, fields in frames(raw, kind, counts):
                if grid_reference is None:
                    grid_reference = (lon, lat)
                    valid_coords, masks = grid_regions(lon, lat)
                    in_scope = np.logical_or.reduce(list(masks.values()))
                    audit["grid_shape"] = list(lon.shape)
                    audit["grid_extent"] = {
                        key: [float(np.nanmin(values)), float(np.nanmax(values))]
                        for key, values in zip(("longitude", "latitude"), grid_reference)
                    }
                    audit["region_grid_counts"] = {
                        name: int(mask.sum()) for name, mask in masks.items()
                    }
                elif any(not np.array_equal(array, reference, equal_nan=True)
                         for array, reference in zip((lon, lat), grid_reference)):
                    raise ValueError(f"Grid changed at {kind} {period}")

                valid_fields = np.logical_and.reduce(
                    [np.isfinite(field) & (field >= 0) for field in fields.values()]
                )
                counts["grid_rows_before_qc"] += lon.size
                counts["invalid_coordinates"] += int((~valid_coords).sum())
                counts["outside_regions"] += int((valid_coords & ~in_scope).sum())
                counts["invalid_pollutants"] += int((in_scope & ~valid_fields).sum())
                counts["selected_grid_rows"] += int((in_scope & valid_fields).sum())
                if kind == "year" and period in {"2013", "2018"}:
                    annual_fields[period] = fields[PM25]
                for name, region_mask in masks.items():
                    keep = region_mask & valid_fields
                    grid_ids = np.flatnonzero(keep).astype("int32")
                    if not grid_ids.size:
                        raise ValueError(f"No valid data for {name} at {kind} {period}")
                    regional[kind].append({
                        "period": period, "region": name, "valid_grid_count": len(grid_ids),
                        "candidate_grid_count": audit["region_grid_counts"][name],
                        **{field: round(float(values[keep].mean(dtype=np.float64)), 6)
                           for field, values in fields.items()},
                        "pm25_p90_ug_m3": round(float(np.percentile(fields[PM25][keep], 90)), 6),
                    })
                    if kind == "month":
                        table = pa.table({
                            "month": [period] * len(grid_ids),
                            "region": [name] * len(grid_ids),
                            "grid_id": grid_ids,
                            "longitude": lon[keep],
                            "latitude": lat[keep],
                            **{field: values[keep] for field, values in fields.items()},
                        })
                        if writer is None:
                            writer = pq.ParquetWriter(outfile, table.schema, compression="zstd")
                        writer.write_table(table)
        finally:
            if writer is not None:
                writer.close()

        removed = sum(counts[key] for key in
                      ("invalid_coordinates", "outside_regions", "invalid_pollutants"))
        if counts["grid_rows_before_qc"] != removed + counts["selected_grid_rows"]:
            raise ValueError(f"Filter counts do not balance for {kind}")
        audit["archives"][kind] = dict(counts)
        write_csv(output / f"region_{kind}.csv", regional[kind])

    annual_from_month = []
    annual = {(row["period"], row["region"]): row for row in regional["year"]}
    for year in YEARS:
        for name in REGIONS:
            monthly = [row for row in regional["month"]
                       if row["period"][:4] == str(year) and row["region"] == name]
            weights = [calendar.monthrange(year, int(row["period"][5:]))[1] for row in monthly]
            row = {"year": year, "region": name}
            for field in POLLUTANTS.values():
                weighted = float(np.average([month[field] for month in monthly], weights=weights))
                row[f"{field}_from_month"] = round(weighted, 6)
                row[f"{field}_published"] = annual[str(year), name][field]
                row[f"{field}_difference"] = round(weighted - row[f"{field}_published"], 6)
            annual_from_month.append(row)
    write_csv(output / "annual_comparison.csv", annual_from_month)
    (output / "quality.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    return grid_reference, annual_fields, regional


def figures(output, grid_reference, annual_fields, regional):
    plt.rcParams.update({
        "font.family": "serif", "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "font.size": 12, "axes.labelcolor": "#19262e", "text.color": "#19262e",
        "axes.edgecolor": "#617680", "axes.spines.top": False, "axes.spines.right": False,
    })
    lon, lat = grid_reference
    fig, ax = plt.subplots(figsize=(8.2, 3.45), layout="constrained")
    ax.scatter(lon[::3, ::3], lat[::3, ::3], s=1.1, color="#428295", alpha=0.42, rasterized=True)
    for name, (left, right, bottom, top) in REGIONS.items():
        ax.add_patch(Rectangle((left, bottom), right-left, top-bottom, facecolor="white",
                               linewidth=1.4, edgecolor=COLORS[name], alpha=0.95))
        ax.text(right + .7, (top + bottom) / 2, name, color=COLORS[name],
                va="center", fontweight="bold", fontsize=10,
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    ax.set(xlabel="Longitude (°E)", ylabel="Latitude (°N)", xlim=(58, 156), ylim=(8, 60))
    ax.set_aspect("equal")
    fig.savefig(output / "grid-scope.png", dpi=230)
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(8.3, 5.0), sharex=True, layout="constrained")
    monthly = regional["month"]
    ticks = [datetime(year, 1, 1) for year in YEARS]
    shared_max = np.ceil(max(row[PM25] for row in monthly) / 20) * 20
    for ax, name in zip(axes, REGIONS):
        samples = [row for row in monthly if row["region"] == name]
        dates = [datetime.strptime(row["period"], "%Y-%m") for row in samples]
        values = [row[PM25] for row in samples]
        ax.plot(dates, values, color=COLORS[name], linewidth=1.65)
        ax.fill_between(dates, values, alpha=0.12, color=COLORS[name])
        ax.set_ylim(0, shared_max)
        ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.set_title(name, loc="left", fontsize=12, fontweight="bold", color=COLORS[name])
        ax.grid(axis="y", color="#dbe3e6", linewidth=0.65)
        ax.set_axisbelow(True)
    axes[-1].set_xticks(ticks, list(YEARS))
    fig.supylabel("PM2.5 (µg/m³)", fontsize=12)
    fig.savefig(output / "monthly-pm25.png", dpi=230)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(8.3, 3.8), sharex=True, sharey=True, layout="constrained")
    for ax, (year, values) in zip(axes, annual_fields.items()):
        plot = ax.pcolormesh(lon, lat, values, cmap="YlOrRd", vmin=0, vmax=100, shading="auto",
                             rasterized=True)
        for name, (left, right, bottom, top) in REGIONS.items():
            ax.add_patch(Rectangle((left, bottom), right-left, top-bottom, fill=False,
                                   linewidth=1.0, edgecolor="#183f57"))
            ax.text(right + 0.35, (top+bottom)/2, name, color="#183f57",
                    fontsize=9, va="center", fontweight="bold")
        ax.set(xlim=(104, 128), ylim=(19, 44), xlabel="Longitude (°E)")
        ax.set_title(year, loc="left", fontweight="bold")
        ax.set_aspect("equal")
    axes[0].set_ylabel("Latitude (°N)")
    fig.colorbar(plot, ax=axes, extend="max", fraction=0.052, label="PM2.5 (µg/m³)")
    fig.savefig(output / "annual-pm25.png", dpi=230)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    derived = args.data / "processed"
    derived.mkdir(parents=True, exist_ok=True)
    figure_path = args.data / "figures"
    figure_path.mkdir(parents=True, exist_ok=True)
    figures(figure_path, *prepare(args.data / "raw", derived))


if __name__ == "__main__":
    main()

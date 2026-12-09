"""The benchmark task, defined once and shared by every bench script.

Task: average trip_miles per calendar day of trip_start_timestamp.

Both libraries read the whole 10-column file (no column projection): pizzlies'
read_csv has no usecols, so projecting in pandas only would make the read
steps do different work.
"""
FMT = "%Y-%m-%dT%H:%M:%S"


def pandas_read(path):
    import pandas as pd

    return pd.read_csv(path)


def pandas_compute(df):
    import pandas as pd

    # .dt.floor("D") keeps native datetime64; .dt.date would box 500k Python
    # date objects into an object array before grouping.
    day = pd.to_datetime(df["trip_start_timestamp"], format=FMT).dt.floor("D")
    return df.groupby(day)["trip_miles"].mean().sort_index()


def pizzlies_read(path):
    import pizzlies as pz

    return pz.read_csv(str(path))


def pizzlies_compute(df):
    import pizzlies as pz

    # .str.to_date parses straight to a date (same values as
    # .str.to_datetime(FMT).dt.date(), checked in avg_miles_per_day.py).
    return (
        df.with_columns(day=pz.col("trip_start_timestamp").str.to_date(FMT))
        .group_by("day")
        .agg(pz.col("trip_miles").mean())
        .sort("day")
    )


LIBS = {
    "pandas": (pandas_read, pandas_compute),
    "pizzlies": (pizzlies_read, pizzlies_compute),
}


def result_days_values(lib, res):
    """(ISO day strings, mean values) for either library's result."""
    if lib == "pandas":
        return [d.date().isoformat() for d in res.index], res.tolist()
    return [d.isoformat() for d in res["day"].to_list()], res["trip_miles"].to_list()

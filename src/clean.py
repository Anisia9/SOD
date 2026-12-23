# ДЗ 3 

import argparse
import json
from pathlib import Path

import pandas as pd

DEFAULT_INPUT = Path("data/raw/airbnb_bronx.csv")
DEFAULT_OUTPUT_DIR = Path("data/processed")

ROOM_TYPES = {"Entire home/apt", "Private room", "Shared room"}
NUMBER_COLUMNS = ["latitude", "longitude", "price", "minimum_nights", "number_of_reviews",
                  "reviews_per_month", "calculated_host_listings_count", "availability_365"]


LONG_TERM_NIGHTS = 30  # от 30 ночей это уже помесячная аренда


def log_step(journal, field, rule, why, before, after, lost):
    # одна строка журнала очистки
    journal.append({
        "field": field,
        "rule": rule,
        "why": why,
        "rows_before": before,
        "rows_after": after,
        "rows_removed": before - after,
        "what_could_lose": lost,
    })


def convert_types(df, journal):
    before = len(df)
    df = df.copy()


    for col in NUMBER_COLUMNS:
        parsed = pd.to_numeric(df[col], errors="coerce")
        bad = df[col].notna() & parsed.isna()
        if bad.any():
            raise ValueError(f"не число в {col}: {df.loc[bad, col].head(3).tolist()}")
        df[col] = parsed

    # дата последнего отзыва была текстом
    parsed = pd.to_datetime(df["last_review"], format="%Y-%m-%d", errors="coerce")
    bad = df["last_review"].notna() & parsed.isna()
    if bad.any():
        raise ValueError(f"некорректная дата: {df.loc[bad, 'last_review'].head(3).tolist()}")
    df["last_review"] = parsed

    # id это идентификатор
    df["id"] = df["id"].astype("string")

    log_step(journal, "все", "категоризирование по типам",
             "last_review был текстом, числа читались как текст; ошибки парсинга запрещены",
             before, len(df), "ничего")
    return df


def drop_exact_duplicates(df, journal):
    before = len(df)
    df = df.drop_duplicates()
    log_step(journal, "все", "удалить дубликаты строк",
             "одно и то же объявление не должно считаться дважды",
             before, len(df), "ничего")
    return df


def check_key(df, journal):
    before = len(df)
    dup_ids = df["id"].duplicated(keep=False)
    if dup_ids.any():
        raise ValueError(f"id повторяется с разными данными: {df.loc[dup_ids, 'id'].unique()[:5]}")
    log_step(journal, "id", "проверка уникальности ключа",
             "id - бизнес-ключ объявления",
             before, len(df), "ничего")
    return df


def fill_reviews_per_month(df, journal):
    before = len(df)
    df = df.copy()
    no_reviews = df["number_of_reviews"] == 0
    # где отзывов нет вообще
    df.loc[no_reviews & df["reviews_per_month"].isna(), "reviews_per_month"] = 0
    df["has_reviews"] = ~no_reviews
    log_step(journal, "reviews_per_month",
             f"NaN -> 0, если number_of_reviews = 0 ({int(no_reviews.sum())} строк)",
             "пропуск значит не 'неизвестно', а 'отзывов не было'",
             before, len(df), "ничего; last_review остается пустым")
    return df


def drop_zero_price(df, journal):
    before = len(df)
    df = df[df["price"] > 0]
    log_step(journal, "price", "удалить price <= 0",
             "бесплатной ночи не бывает, это ошибка в данных",
             before, len(df), "1 объявление, если хозяин просто не указал цену")
    return df


def add_flags(df, journal):
    before = len(df)
    df = df.copy()
    df["is_long_term"] = df["minimum_nights"] >= LONG_TERM_NIGHTS
    df["is_inactive"] = (df["number_of_reviews"] == 0) & (df["availability_365"] == 0)
    log_step(journal, "minimum_nights, availability_365",
             f"флаги: от {LONG_TERM_NIGHTS} ночей ({int(df['is_long_term'].sum())}), "
             f"неактивные ({int(df['is_inactive'].sum())})",
             "такие объявления возможны, поэтому не удаляю, а помечаю",
             before, len(df), "ничего, строки не удаляются")
    return df


def validate(df, journal, raw_rows):
    before = len(df)
    assert df["id"].notna().all() and df["id"].is_unique, "id пустой или не уникален"
    assert df[["room_type", "price", "neighbourhood"]].notna().all().all(), "пропуски в критичных полях"
    assert set(df["room_type"]) <= ROOM_TYPES, "неизвестный тип жилья"
    assert (df["neighbourhood_group"] == "Bronx").all(), "в снимке не только Бронкс"
    assert (df["price"] > 0).all(), "есть цена <= 0"
    assert df["availability_365"].between(0, 365).all(), "availability_365 вне 0..365"
    assert df["latitude"].between(40.78, 40.92).all() and df["longitude"].between(-73.94, -73.74).all(), \
        "координаты не в Бронксе"
    assert (df["last_review"].isna() == ~df["has_reviews"]).all(), "last_review не сходится с number_of_reviews"
    assert df["reviews_per_month"].notna().all(), "остались пропуски в reviews_per_month"
    assert len(df) / raw_rows >= 0.95, "удалено больше 5% строк"
    log_step(journal, "все", "assert-проверки",
             "ключ, критичные поля, категории, диапазоны, даты, доля строк",
             before, len(df), "ничего, только проверка")
    return df


def clean_dataframe(raw):
    journal = []
    clean = (
        raw.pipe(convert_types, journal)
        .pipe(drop_exact_duplicates, journal)
        .pipe(check_key, journal)
        .pipe(fill_reviews_per_month, journal)
        .pipe(drop_zero_price, journal)
        .pipe(add_flags, journal)
        .pipe(validate, journal, len(raw))
    )
    return clean, pd.DataFrame(journal)


def build_quality_report(raw, clean):
    return {
        "input_rows": len(raw),
        "output_rows": len(clean),
        "exact_duplicates": int(raw.duplicated().sum()),
        "id_unique": bool(clean["id"].is_unique),
        "listings_without_reviews": int((~clean["has_reviews"]).sum()),
        "long_term": int(clean["is_long_term"].sum()),
        "inactive": int(clean["is_inactive"].sum()),
        "median_price_by_room_type": clean.groupby("room_type")["price"].median().to_dict(),
    }


def main():
    parser = argparse.ArgumentParser(description="очистка снимка Airbnb Бронкс")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(f"нет входного файла {args.input}, сначала python src/collect.py")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    # читаем все как текст, типы приводим сами в convert_types
    raw = pd.read_csv(args.input, dtype=str)
    clean, journal = clean_dataframe(raw)

    
    clean.to_csv(args.output_dir / "clean.csv", index=False)
    journal.to_csv(args.output_dir / "cleaning_journal.csv", index=False)
    report = build_quality_report(raw, clean)
    (args.output_dir / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(journal[["field", "rule", "rows_before", "rows_after"]].to_string(index=False))
    print("\nвсе проверки прошли")
    print(f"строк: {len(raw)} -> {len(clean)}")
    print("медиана цены:", report["median_price_by_room_type"])


if __name__ == "__main__":
    main()

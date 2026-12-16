# ДЗ 2
# источник: Airbnb NYC 2019 (kaggle), берем объявления только по Бронксу
# запуск: python src/collect.py

import requests
import pandas as pd
from datetime import datetime
import io

url = "https://raw.githubusercontent.com/ManarOmar/New-York-Airbnb-2019/master/AB_NYC_2019.csv"


def download(url):
    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print("ошибка при скачивании:", e)
        raise
    print("статус", resp.status_code)
    text = resp.text
    df = pd.read_csv(io.StringIO(text))
    return df


def get_bronx(df):
    bronx = df[df.neighbourhood_group == "Bronx"]
    print("в бронксе", len(bronx))
    # имена и id хозяев это персональные данные, убираем
    bronx = bronx.drop(["name", "host_id", "host_name"], axis=1)
    bronx = bronx[:1100]  # чтобы было не больше 1100 строк
    return bronx


def save(df):
    # дата и время в названии, чтобы новый запуск не убирал прошлые
    now = datetime.now()
    filename = "data/raw/airbnb_bronx_" + now.strftime("%Y-%m-%d_%H%M") + ".csv"
    df.to_csv(filename, index=False)
    print("сохранила в", filename)


df = download(url)
print(df.shape)
df2 = get_bronx(df)
print(df2.shape)
save(df2)

import requests
from dotenv import load_dotenv
import os
import json
import time
from datetime import datetime, timedelta

load_dotenv()
API_KEY = os.getenv("API_KEY")

CACHE_FILE = "weather_cache.json"
CACHE_MAX_AGE_HOURS = 3

# --- Кэширование ---

def load_cache() -> dict:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}
    return {}

def save_cache(data: dict):
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def is_cache_valid(cache: dict) -> bool:
    if not cache:
        return False
    fetched_at = cache.get("fetched_at")
    if not fetched_at:
        return False
    try:
        fetch_time = datetime.fromisoformat(fetched_at)
        return datetime.now() - fetch_time < timedelta(hours=CACHE_MAX_AGE_HOURS)
    except ValueError:
        return False

# --- Ретраи ---

def get_with_retry(url: str, max_retries: int = 3) -> dict:
    delays = [1, 2, 4]  # экспоненциальная пауза: 1s, 2s, 4s
    
    for attempt in range(max_retries):
        try:
            response = requests.get(url, timeout=10)
            
            if response.status_code == 429:
                print(f"  [Попытка {attempt + 1}/{max_retries}] Лимит запросов (429). Пауза {delays[attempt]}с...")
                time.sleep(delays[attempt])
                continue
            elif response.status_code >= 500:
                print(f"  [Попытка {attempt + 1}/{max_retries}] Ошибка сервера ({response.status_code}). Пауза {delays[attempt]}с...")
                time.sleep(delays[attempt])
                continue
            elif response.status_code == 401:
                print("  Ошибка авторизации (401). Проверь API_KEY в .env")
                return {}
            
            response.raise_for_status()
            return response.json()
            
        except requests.exceptions.Timeout:
            print(f"  [Попытка {attempt + 1}/{max_retries}] Таймаут. Пауза {delays[attempt]}с...")
            time.sleep(delays[attempt])
        except requests.exceptions.ConnectionError:
            print(f"  [Попытка {attempt + 1}/{max_retries}] Ошибка сети. Пауза {delays[attempt]}с...")
            time.sleep(delays[attempt])
        except requests.exceptions.RequestException as e:
            print(f"  Критическая ошибка: {e}")
            return {}
    
    print("  Все попытки исчерпаны.")
    return {}

# --- API ---

def get_coordinates(city: str) -> tuple:
    url = f"https://api.openweathermap.org/geo/1.0/direct?q={city}&limit=5&appid={API_KEY}"
    data = get_with_retry(url)
    if data and len(data) > 0:
        return data[0]['lat'], data[0]['lon']
    return None

def get_weather_by_coordinates(latitude: float, longitude: float) -> dict:
    url = f"https://api.openweathermap.org/data/2.5/weather?lat={latitude}&lon={longitude}&appid={API_KEY}&units=metric"
    return get_with_retry(url)

def get_current_weather(city: str = None, latitude: float = None, longitude: float = None) -> dict:
    # 1. Проверяем кэш
    cache = load_cache()
    if is_cache_valid(cache):
        print("  [Кэш] Найдены свежие данные (< 3 часов). Вывести? (y/n): ", end="")
        choice = input().strip().lower()
        if choice == 'y':
            return cache.get("weather")
    
    # 2. Загружаем новые данные
    print("  Загружаем свежие данные из сети...")
    
    if city:
        coords = get_coordinates(city)
        if not coords:
            print("  Не удалось получить координаты города.")
            return None
        lat, lon = coords
    elif latitude is not None and longitude is not None:
        lat = latitude
        lon = longitude
    else:
        print("  Укажите город или координаты.")
        return None
    
    weather = get_weather_by_coordinates(lat, lon)
    if not weather:
        print("  Не удалось получить погоду из сети.")
        return None
    
    # 3. Сохраняем в кэш
    cache_data = {
        "city": city or f"{lat}, {lon}",
        "lat": lat,
        "lon": lon,
        "fetched_at": datetime.now().isoformat(),
        "weather": weather
    }
    save_cache(cache_data)
    print("  Данные сохранены в кэш.")
    
    return weather

def print_weather(data: dict):
    if not data:
        print("Нет данных для отображения. Проверь API_KEY или подключение к сети.")
        return
    
    main = data.get("main", {})
    weather_list = data.get("weather", [])
    wind = data.get("wind", {})
    
    if not main and not weather_list:
        print("Ответ API не содержит ожидаемых данных. Проверь API_KEY.")
        return
    
    print(f"\n  === Погода ===")
    print(f"  Город: {data.get('name', 'N/A')}")
    print(f"  Температура: {main.get('temp', 'N/A')}°C")
    print(f"  Ощущается как: {main.get('feels_like', 'N/A')}°C")
    print(f"  Давление: {main.get('pressure', 'N/A')} гПа")
    print(f"  Влажность: {main.get('humidity', 'N/A')}%")
    if weather_list:
        print(f"  Описание: {weather_list[0].get('description', 'N/A')}")
    print(f"  Ветер: {wind.get('speed', 'N/A')} м/ч")
    print(f"  =================\n")

def main():
    print("Режимы ввода:")
    print("1 — по городу")
    print("2 — по координатам (например, 55.7504, 37.6175)")
    print("0 — выход")
    
    while True:
        choice = input("\nВыберите режим: ").strip()
        
        if choice == "0":
            print("Выход.")
            break
        elif choice == "1":
            city = input("Введите название города: ").strip()
            if not city:
                print("Город не введён.")
                continue
            print(f"Получаем погоду для города: {city}")
            result = get_current_weather(city=city)
            print_weather(result)
        elif choice == "2":
            try:
                lat = float(input("Широта (lat) (например, 55.7504): ").strip())
                lon = float(input("Долгота (lon) (например, 37.6175): ").strip())
            except ValueError:
                print("Некорректные координаты.")
                continue
            print(f"Получаем погоду для координат: {lat}, {lon}")
            result = get_current_weather(latitude=lat, longitude=lon)
            print_weather(result)
        else:
            print("Неизвестный режим.")

if __name__ == "__main__":
    main()
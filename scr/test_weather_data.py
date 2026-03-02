import requests
import datetime
import urllib3
import json
import os
from dotenv import load_dotenv
import sqlalchemy
import urllib.parse

dotenv_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(dotenv_path)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def get_weather_data(api_key):
    if not api_key:
        raise Exception("API Key not found in environment variables.")
    
    url = f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/O-A0002-001?Authorization={api_key}"
    print(f"api get data...")
    
    response = requests.get(url, verify=False)
    if response.status_code != 200:
        raise Exception(f"API request failed: {response.status_code} {response.text}")
    
    data = response.json()
    stations = data.get('records', {}).get('Station', [])
    
    pingtung_stations = [s for s in stations if s.get('GeoInfo', {}).get('CountyName') == '屏東縣']
    return pingtung_stations

def determine_weather_type(rainfall):
    """
    無雨: 雨量 <= 0
    陣雨: 0 < 雨量 < 15
    雷雨: 雨量 >= 15
    """
    try:
        val = float(rainfall)
        if val <= 0:
            return "無雨"
        elif 0 < val < 15:
            return "陣雨"
        else:
            return "雷雨"
    except (ValueError, TypeError):
        return "無雨"

def process_data(stations):
    processed_records = []
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    for s in stations:
        geo = s.get('GeoInfo', {})
        coords = geo.get('Coordinates', [])
        lat, lon = None, None
        for c in coords:
            if c.get('CoordinateName') == 'WGS84':
                lat = float(c.get('StationLatitude'))
                lon = float(c.get('StationLongitude'))
                break
        
        obs_time_raw = s.get('ObsTime', {}).get('DateTime')
        obs_time = obs_time_raw.replace('T', ' ').split('+')[0] if obs_time_raw else None
            
        rainfall = s.get('RainfallElement', {})
        past1hr = float(rainfall.get('Past1hr', {}).get('Precipitation', 0))
        past3hr = float(rainfall.get('Past3hr', {}).get('Precipitation', 0))
        
        record = {
            "StationId": s.get('StationId'),
            "StationName": s.get('StationName'),
            "CountyName": geo.get('CountyName'),
            "TownName": geo.get('TownName'),
            "StationLat": lat,
            "StationLon": lon,
            "ObsTime": obs_time,
            "Past1hr": past1hr,
            "Past3hr": past3hr,
            "Weather1hr": determine_weather_type(past1hr),
            "Weather3hr": determine_weather_type(past3hr),
            "CreatedDateTime": now,
            "CreatedBy": "Administrator",
            "LastUpdatedDateTime": now,
            "LastUpdatedBy": "Administrator"
        }
        processed_records.append(record)
    
    return processed_records


""" 
.env file edit
DB_SERVER=your_server
DB_NAME=your_database
DB_USER=your_username
DB_PASSWORD=your_password

"""

def get_db_engine():
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_NAME")
    username = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    
    if not all([server, database, username, password]):
        print("warning: database connection information is incomplete, skip database writing.")
        return None

    password_encoded = urllib.parse.quote_plus(password)
    
    connection_string = f"mssql+pyodbc://{username}:{password_encoded}@{server}/{database}?driver=ODBC+Driver+17+for+SQL+Server&TrustServerCertificate=yes"
    
    try:
        engine = sqlalchemy.create_engine(connection_string)
        return engine
    except Exception as e:
        print(f"fail to connect to database: {e}")
        return None

def save_to_db(data_list):
    if not data_list:
        return

    engine = get_db_engine()
    if not engine:
        return

    table_name = "[RC_ObsPrecipitation_HT]"
    
    # MERGE (in SQL Server)
    merge_sql = sqlalchemy.text(f"""
        MERGE INTO {table_name} AS target
        USING (SELECT 
            :StationId AS StationId,
            :StationName AS StationName,
            :CountyName AS CountyName,
            :TownName AS TownName,
            :StationLat AS StationLat,
            :StationLon AS StationLon,
            :ObsTime AS ObsTime,
            :Past1hr AS Past1hr,
            :Past3hr AS Past3hr,
            :Weather1hr AS Weather1hr,
            :Weather3hr AS Weather3hr,
            :CreatedDateTime AS CreatedDateTime,
            :CreatedBy AS CreatedBy,
            :LastUpdatedDateTime AS LastUpdatedDateTime,
            :LastUpdatedBy AS LastUpdatedBy
        ) AS source
        ON target.StationId = source.StationId AND target.ObsTime = source.ObsTime
        WHEN MATCHED THEN
            UPDATE SET 
                LastUpdatedDateTime = source.LastUpdatedDateTime,
                LastUpdatedBy = source.LastUpdatedBy
        WHEN NOT MATCHED THEN
            INSERT (StationId, StationName, CountyName, TownName, StationLat, StationLon, 
                    ObsTime, Past1hr, Past3hr, Weather1hr, Weather3hr, 
                    CreatedDateTime, CreatedBy, LastUpdatedDateTime, LastUpdatedBy)
            VALUES (source.StationId, source.StationName, source.CountyName, source.TownName, 
                    source.StationLat, source.StationLon, source.ObsTime, source.Past1hr, 
                    source.Past3hr, source.Weather1hr, source.Weather3hr, 
                    source.CreatedDateTime, source.CreatedBy, source.LastUpdatedDateTime, source.LastUpdatedBy);
    """)

    try:
        with engine.begin() as conn:
            inserted_count = 0
            updated_count = 0
            
            for item in data_list:
                s_id = item.get('StationId')
                obs_time_str = item.get('ObsTime')
                
                if not s_id or not obs_time_str:
                    continue

                check_sql = sqlalchemy.text(f"""
                    SELECT 1 FROM {table_name} 
                    WHERE StationId = :StationId AND ObsTime = :ObsTime
                """)
                result = conn.execute(check_sql, {"StationId": s_id, "ObsTime": obs_time_str})
                exists = result.fetchone() is not None
                
                # MERGE
                conn.execute(merge_sql, item)
                
                if exists:
                    updated_count += 1
                else:
                    inserted_count += 1
            
            print(f"\nUPSERT complete: {inserted_count} inserted, {updated_count} updated")

    except Exception as e:
        print(f"\nwrite to database failed: {e}")
        if "Invalid object name" in str(e):
             print(f"table {table_name} does not exist")


if __name__ == "__main__":
    API_KEY = os.getenv("CWA_API_KEY")
    try:
        db_engine = get_db_engine()
        if db_engine:
            with db_engine.connect() as conn:
                print("connect to database success")
        else:
            print("connect to database failed")
            exit(1)

        raw_stations = get_weather_data(API_KEY)
        results = process_data(raw_stations)
        
        save_to_db(results)        
        
    except Exception as e:
        print(f"fail to process data: {e}")

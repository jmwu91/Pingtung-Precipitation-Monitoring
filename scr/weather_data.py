"""
Author: J.M.WU
Date: 2026-01-28

"""

import sys
import logging
import datetime
import urllib.parse
import os

import requests
import sqlalchemy
from dotenv import load_dotenv
from pathlib import Path

# ============================================================================
# Settings
# ============================================================================

# Load environment variables

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Constants
TABLE_NAME = "RC_ObsPrecipitation_HT"
TABLE_NAME_ESCAPED = f"[{TABLE_NAME}]"
API_BASE_URL = "https://opendata.cwa.gov.tw/api/v1/rest/datastore/O-A0002-001"


# ============================================================================
# Utility Functions
# ============================================================================

def safe_float(value, default=0.0):
    """
    Safely convert a value to float.
    
    Args:
        value: The value to convert
        default: Default value if conversion fails
        
    Returns:
        float: The converted float or default value
    """
    
    if value in [None, "-", "N/A", "", "X"]:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def determine_weather_type(rainfall):
    """
    Determine weather type based on rainfall amount.
    
    Rules:
        No Rain: rainfall <= 0
        Shower: 0 < rainfall < 15
        Thunderstorm: rainfall >= 15
        
    Args:
        rainfall: Rainfall amount (mm)
        
    Returns:
        str: Weather type
    """
    val = safe_float(rainfall, 0.0)
    if val <= 0:
        return "無雨"
    elif val < 15:
        return "陣雨"
    else:
        return "雷雨"


# ============================================================================
# API Functions
# ============================================================================

def get_weather_data(api_key):
    """
    Fetch weather data from the Central Weather Administration (CWA) API.
    
    Args:
        api_key: CWA API key
        
    Returns:
        list: List of Pingtung County station data
        
    Raises:
        ValueError: API Key not provided
        requests.RequestException: API request failed
    """
    if not api_key:
        raise ValueError("API Key not set. Please check environment variable CWA_API_KEY")
    
    url = f"{API_BASE_URL}?Authorization={api_key}"
    logger.info("Fetching data from CWA API...")
    
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
    except requests.exceptions.SSLError:
        # If SSL verification fails, log warning and use verify=False (not recommended for production)
        logger.warning("SSL verification failed, attempting to skip verification...")
        response = requests.get(url, verify=False, timeout=30)
        response.raise_for_status()
    except requests.RequestException as e:
        raise requests.RequestException(f"API request failed: {e}")
    
    data = response.json()
    stations = data.get('records', {}).get('Station', [])
    
    # Filter Pingtung County stations
    pingtung_stations = [
        s for s in stations 
        if s.get('GeoInfo', {}).get('CountyName') == '屏東縣'
    ]
    
    logger.info(f"Retrieved {len(pingtung_stations)} Pingtung County station records")
    return pingtung_stations


# ============================================================================
# Data Processing Functions
# ============================================================================

def process_data(stations):
    """
    Process station data, converting to database format.
    
    Args:
        stations: Raw station data list
        
    Returns:
        list: Processed data records list
    """
    processed_records = []
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    for station in stations:
        geo = station.get('GeoInfo', {})
        
        # Get WGS84 coordinates
        lat, lon = None, None
        for coord in geo.get('Coordinates', []):
            if coord.get('CoordinateName') == 'WGS84':
                lat = safe_float(coord.get('StationLatitude'))
                lon = safe_float(coord.get('StationLongitude'))
                break
        
        # Process observation time
        obs_time_raw = station.get('ObsTime', {}).get('DateTime')
        obs_time = None
        if obs_time_raw:
            obs_time = obs_time_raw.replace('T', ' ').split('+')[0]
        
        # Get rainfall data
        rainfall = station.get('RainfallElement', {})
        past1hr = safe_float(rainfall.get('Past1hr', {}).get('Precipitation', 0))
        past3hr = safe_float(rainfall.get('Past3hr', {}).get('Precipitation', 0))
        
        record = {
            "StationId": station.get('StationId'),
            "StationName": station.get('StationName'),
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


# ============================================================================
# Database Functions
# ============================================================================

def get_db_engine():
    """
    Create database connection engine.
    
    Returns:
        sqlalchemy.Engine: Database engine, or None if configuration is incomplete
    """
    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_NAME")
    username = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    
    if not all([server, database, username, password]):
        logger.warning("Database connection info incomplete, skipping database write")
        return None

    password_encoded = urllib.parse.quote_plus(password)
    
    connection_string = (
        f"mssql+pyodbc://{username}:{password_encoded}@{server}/{database}"
        f"?driver=ODBC+Driver+18+for+SQL+Server"
        f"&TrustServerCertificate=yes&Encrypt=no"
    )

    
    try:
        engine = sqlalchemy.create_engine(
            connection_string,
            pool_size=5,
            pool_recycle=3600
        )
        return engine
    except Exception as e:
        logger.error(f"Failed to create database connection: {e}")
        return None


def save_to_db(data_list):
    """
    Save data to database using MERGE for UPSERT operation.
    
    Args:
        data_list: List of data to save
        
    Returns:
        tuple: (inserted_count, updated_count)
    """
    if not data_list:
        logger.warning("No data to save")
        return 0, 0

    engine = get_db_engine()
    if not engine:
        return 0, 0

    # Use OUTPUT clause to track MERGE operation results
    merge_sql = sqlalchemy.text(f"""
        MERGE INTO {TABLE_NAME_ESCAPED} AS target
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
                    source.CreatedDateTime, source.CreatedBy, source.LastUpdatedDateTime, 
                    source.LastUpdatedBy)
        OUTPUT $action AS MergeAction;
    """)

    inserted_count = 0
    updated_count = 0
    skipped_count = 0

    try:
        with engine.begin() as conn:
            for item in data_list:
                station_id = item.get('StationId')
                obs_time = item.get('ObsTime')
                
                if not station_id or not obs_time:
                    skipped_count += 1
                    logger.debug(f"Skipping invalid data: StationId={station_id}, ObsTime={obs_time}")
                    continue

                result = conn.execute(merge_sql, item)
                row = result.fetchone()
                
                if row:
                    action = row[0]
                    if action == 'INSERT':
                        inserted_count += 1
                    elif action == 'UPDATE':
                        updated_count += 1
            
            logger.info(f"UPSERT complete: {inserted_count} inserted, {updated_count} updated, {skipped_count} skipped")
            return inserted_count, updated_count

    except Exception as e:
        logger.error(f"Failed to write to database: {e}")
        if "Invalid object name" in str(e):
            logger.error(f"Table {TABLE_NAME_ESCAPED} does not exist. Please verify table is created.")
        return 0, 0


# ============================================================================
# Main Program
# ============================================================================

def main():
    """Main program entry point"""
    logger.info("=" * 60)
    logger.info("Weather Data Scraper")
    logger.info("=" * 60)
    
    # Get API Key
    api_key = os.getenv("CWA_API_KEY")
    if not api_key:
        logger.error("CWA_API_KEY environment variable is not set")
        sys.exit(1)
    
    # Test database connection
    db_engine = get_db_engine()
    if db_engine:
        try:
            with db_engine.connect() as conn:
                logger.info("Database connection successful")
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            sys.exit(1)
    else:
        logger.error("Unable to establish database connection")
        sys.exit(1)
    
    try:
        # Get weather data
        raw_stations = get_weather_data(api_key)
        
        # Process data
        processed_data = process_data(raw_stations)
        logger.info(f"Processed {len(processed_data)} records")
        
        # Save to database
        inserted, updated = save_to_db(processed_data)
        
        logger.info("=" * 60)
        logger.info("Execution completed successfully")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"Execution failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

# Weather Data

從中央氣象署 Open Data API 抓取屏東縣雨量觀測資料並存入 SQL Server 資料庫。

---

## 資料來源

- **會員註冊**（取得 API 授權碼）：https://opendata.cwa.gov.tw/userLogin
- **資料集說明**：https://opendata.cwa.gov.tw/dataset/observation/O-A0002-001
- **API 文件**：https://opendata.cwa.gov.tw/dist/opendata-swagger.html

---

## 快速開始

### 1. 安裝相依套件

請先安裝 [uv](https://docs.astral.sh/uv/)，然後執行：

```powershell
cd weather_data
uv sync
```

### 2. 設定環境變數

在 `scr` 資料夾下建立 `.env` 檔案：

```env
# CWA API Key（從氣象署取得）
CWA_API_KEY=toker

# 資料庫連線資訊
DB_SERVER=your_server
DB_NAME=your_database
DB_USER=your_username
DB_PASSWORD=your_password

```

### 3. 執行程式

```powershell
uv run .\scr\weather_data.py
```

---

## 資料表

- **資料表名稱**：`[RC_ObsPrecipitation_HT]`
- **目標資料庫**：`[PIFSTInput].[dbo].[RC_ObsPrecipitation_HT]`
- **介接頻率**：每小時
- **資料範圍**：屏東縣測站

---

## 專案結構

```
weather_data/
├── pyproject.toml      # 專案設定與相依套件
├── uv.lock             # 套件版本鎖定
├── README.md           # 本文件
└── scr/
    ├── .env            # 環境變數（需自行建立）
    ├── weather_data.py # 正式版程式
    └── test_weather_data.py  # 測試版程式
```

---

## 系統需求

- Python >= 3.13
- ODBC Driver 17 for SQL Server
- uv（Python 套件管理工具）

---

## 相依套件

- `requests` - HTTP 請求
- `sqlalchemy` - 資料庫 ORM
- `pyodbc` - SQL Server 連線
- `python-dotenv` - 環境變數管理
CREATE TABLE [RC_ObsPrecipitation_HT]
(
    [StationId] NVARCHAR(10) NOT NULL,-- 測站ID
    [StationName] NVARCHAR(100),-- 測站名稱
    [CountyName] NVARCHAR(100),-- 縣市名稱
    [TownName] NVARCHAR(100),-- 市鄉鎮區名稱
    [StationLat] FLOAT,-- 測站緯度
    [StationLon] FLOAT,-- 測站經度
    [ObsTime] DATETIME NOT NULL,-- 觀測時間
    [Past1hr] FLOAT,-- 過去一小時的雨量
    [Past3hr] FLOAT,-- 過去三小時的雨量
    [Weather1hr] NVARCHAR(10),-- 過去一小時的天氣類型
    [Weather3hr] NVARCHAR(10),-- 過去三小時的天氣類型
    [CreatedDateTime] DATETIME,-- 資料創建時間
    [CreatedBy] NVARCHAR(50),-- 資料創建者
    [LastUpdatedDateTime] DATETIME,-- 資料更新時間
    [LastUpdatedBy] NVARCHAR(50),-- 資料更新者

    PRIMARY KEY ([StationId], [ObsTime])
);

SELECT TOP (1000)
    [ObsTime]
      , [Past1hr]
      , [Past3hr]
      , [Weather1hr]
      , [Weather3hr]
      , [CreatedDateTime]
      , [CreatedBy]
      , [LastUpdatedDateTime]
FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
ORDER BY ObsTime DESC
;



-- 查詢：找出在歷史中存在，但在最新批次中消失的站點
WITH
    AllStations
    AS
    (
        SELECT DISTINCT StationName, StationId
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
    ),
    LatestBatch
    AS
    (
        SELECT StationName
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
        WHERE CreatedDateTime = (SELECT MAX(CreatedDateTime)
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT])
    )

SELECT A.StationId, A.StationName
FROM AllStations A
    LEFT JOIN LatestBatch L ON A.StationName = L.StationName
WHERE L.StationName IS NULL
;


-- 查詢：找出最新批次中新增的站點（之前不存在的站點）
WITH
    HistoricalStations
    AS
    (
        SELECT DISTINCT StationName, StationId
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
        WHERE CreatedDateTime < (SELECT MAX(CreatedDateTime)
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT])
    ),
    LatestBatch
    AS
    (
        SELECT DISTINCT StationName, StationId
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
        WHERE CreatedDateTime = (SELECT MAX(CreatedDateTime)
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT])
    )

SELECT L.StationId, L.StationName
FROM LatestBatch L
    LEFT JOIN HistoricalStations H ON L.StationName = H.StationName
WHERE H.StationName IS NULL
;


-- 查詢：找出只出現一次的測站
SELECT StationId, StationName, COUNT(*) AS RecordCount
FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
GROUP BY StationId, StationName
HAVING COUNT(*) = 1
ORDER BY StationName
;


-- 查詢：比較最近兩個批次，找出最新批次多出來的測站
WITH
    LatestTwoBatches
    AS
    (
        SELECT DISTINCT CreatedDateTime
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
    ),
    RankedBatches
    AS
    (
        SELECT CreatedDateTime,
            ROW_NUMBER() OVER (ORDER BY CreatedDateTime DESC) AS BatchRank
        FROM LatestTwoBatches
    ),
    LatestBatch
    AS
    (
        SELECT DISTINCT StationId, StationName
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
        WHERE CreatedDateTime = (SELECT CreatedDateTime
        FROM RankedBatches
        WHERE BatchRank = 1)
    ),
    PreviousBatch
    AS
    (
        SELECT DISTINCT StationId, StationName
        FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
        WHERE CreatedDateTime = (SELECT CreatedDateTime
        FROM RankedBatches
        WHERE BatchRank = 2)
    )

SELECT L.StationId, L.StationName, '新增' AS Status
FROM LatestBatch L
    LEFT JOIN PreviousBatch P ON L.StationName = P.StationName
WHERE P.StationName IS NULL
;


-- 查詢：查看每個批次的測站數量
SELECT CreatedDateTime,
    COUNT(DISTINCT StationName) AS StationCount,
    COUNT(*) AS RecordCount
FROM [X271].[dbo].[RC_ObsPrecipitation_HT]
GROUP BY CreatedDateTime
ORDER BY CreatedDateTime DESC
;


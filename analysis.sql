CREATE TABLE #dim_borough (
    borough varchar(20) PRIMARY KEY
);
INSERT #dim_borough VALUES ('BRONX'), ('BROOKLYN'), ('MANHATTAN'), ('QUEENS'), ('STATEN ISLAND'), ('UNKNOWN');

CREATE TABLE #dim_date (
    crash_date date PRIMARY KEY,
    month_start date NOT NULL,
    weekday_monday_1 tinyint NOT NULL
);
INSERT #dim_date
SELECT DISTINCT crash_date,
       DATEFROMPARTS(YEAR(crash_date), MONTH(crash_date), 1),
       ((DATEDIFF(day, CONVERT(date, '19000101'), crash_date) % 7 + 7) % 7) + 1
FROM #staging;

CREATE TABLE #fact_collision (
    collision_id int PRIMARY KEY,
    crash_date date NOT NULL,
    crash_time time(0),
    borough varchar(20) NOT NULL,
    latitude decimal(9,6),
    longitude decimal(9,6),
    persons_injured int,
    persons_killed int,
    factor_1 nvarchar(200),
    factor_2 nvarchar(200),
    vehicle_type_1 nvarchar(100),
    vehicle_type_2 nvarchar(100)
);
IF EXISTS (
    SELECT 1 FROM #staging s
    LEFT JOIN #dim_borough b ON s.borough = b.borough
    WHERE b.borough IS NULL OR s.collision_id <= 0
       OR s.persons_injured < 0 OR s.persons_killed < 0
       OR (s.latitude IS NULL AND s.longitude IS NOT NULL)
       OR (s.latitude IS NOT NULL AND s.longitude IS NULL)
       OR s.latitude NOT BETWEEN 40.45 AND 40.95
       OR s.longitude NOT BETWEEN -74.30 AND -73.65
)
    THROW 50001, 'Invalid collision staging data.', 1;

INSERT #fact_collision
SELECT collision_id, crash_date, crash_time, borough, latitude, longitude,
       persons_injured, persons_killed, factor_1, factor_2, vehicle_type_1, vehicle_type_2
FROM #staging;

SELECT COUNT(*) AS reported_crashes, SUM(persons_injured) AS persons_injured,
       SUM(persons_killed) AS persons_killed, COUNT(latitude) AS valid_coordinate_pairs,
       COUNT(CASE WHEN borough = 'UNKNOWN' THEN 1 END) AS missing_borough,
       COUNT(*) - COUNT(persons_injured) AS missing_injury_counts,
       COUNT(*) - COUNT(persons_killed) AS missing_fatality_counts,
       COUNT(*) - COUNT(crash_time) AS missing_times
FROM #fact_collision;

SELECT d.month_start, COUNT(*) AS reported_crashes, SUM(f.persons_injured) AS persons_injured,
       SUM(f.persons_killed) AS persons_killed
FROM #fact_collision f
JOIN #dim_date d ON d.crash_date = f.crash_date
GROUP BY d.month_start ORDER BY d.month_start;

SELECT b.borough, COUNT(*) AS reported_crashes, SUM(f.persons_injured) AS persons_injured,
       SUM(f.persons_killed) AS persons_killed
FROM #fact_collision f
JOIN #dim_borough b ON b.borough = f.borough
GROUP BY b.borough ORDER BY reported_crashes DESC, b.borough;

SELECT d.weekday_monday_1, DATEPART(hour, f.crash_time) AS local_hour, COUNT(*) AS reported_crashes
FROM #fact_collision f
JOIN #dim_date d ON d.crash_date = f.crash_date
GROUP BY d.weekday_monday_1, DATEPART(hour, f.crash_time)
ORDER BY d.weekday_monday_1, local_hour;

SELECT recorded.label AS contributing_factor, COUNT(DISTINCT f.collision_id) AS reported_crashes
FROM #fact_collision f
CROSS APPLY (VALUES (f.factor_1), (f.factor_2)) recorded(label)
WHERE recorded.label <> 'Unspecified'
GROUP BY recorded.label ORDER BY reported_crashes DESC, recorded.label;

SELECT recorded.label AS recorded_vehicle_type, COUNT(DISTINCT f.collision_id) AS reported_crashes
FROM #fact_collision f
CROSS APPLY (VALUES (f.vehicle_type_1), (f.vehicle_type_2)) recorded(label)
GROUP BY recorded.label ORDER BY reported_crashes DESC, recorded.label;

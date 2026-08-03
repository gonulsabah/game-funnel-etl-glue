-- duplicate event | Null user_id | Ayni device_id ile fallback | Timezone normalize
-- duplicate event bug
WITH deduped AS (
    SELECT 
      *, 
      ROW_NUMBER() OVER (
        PARTITION BY user_id, 
        event_name, 
        device_id 
        ORDER BY 
          event_timestamp ASC
      ) AS row_num 
    FROM 
      events 
    WHERE 
      user_id IS NOT NULL
  ), 
  -- Null user_id olan event'ler icin device_id uzerinden fallback dene.
  -- Ayni device_id'nin baska bir event'inde dolu user_id var mi diye bak.
  device_user_map AS (
    SELECT 
      DISTINCT device_id, 
      user_id 
    FROM 
      events 
    WHERE 
      user_id IS NOT NULL
  ), 
  null_user_fixed AS (
    SELECT 
      COALESCE(e.user_id, m.user_id) AS user_id, 
      e.device_id, 
      e.event_id, 
      e.event_name, 
      e.event_timestamp, 
      e.platform, 
      e.country, 
      e.timezone_offset_minutes, 
      e.is_utc, 
      CASE WHEN e.user_id IS NULL THEN true ELSE false END AS was_null_user_id 
    FROM 
      events e 
      LEFT JOIN device_user_map m ON e.device_id = m.device_id 
    WHERE 
      e.user_id IS NULL
  ), 
  combined AS (
    SELECT 
      user_id, 
      device_id, 
      event_id, 
      event_name, 
      event_timestamp, 
      platform, 
      country, 
      timezone_offset_minutes, 
      is_utc, 
      false AS was_null_user_id 
    FROM 
      deduped 
    WHERE 
      row_num = 1 
    UNION ALL 
    SELECT 
      user_id, 
      device_id, 
      event_id, 
      event_name, 
      event_timestamp, 
      platform, 
      country, 
      timezone_offset_minutes, 
      is_utc, 
      was_null_user_id 
    FROM 
      null_user_fixed 
    WHERE 
      user_id IS NOT NULL 
      -- Ayni device_id, fallback ile de eslesmeyenler dusuyor
      ) 
  -- Timezone normalize: is_utc = false olanlarda offset'i cikararak UTC'ye cevir
SELECT 
  user_id, 
  device_id, 
  event_id, 
  event_name, 
  CASE WHEN is_utc = false THEN date_add(
    'minute', 
    - timezone_offset_minutes, 
    from_iso8601_timestamp(event_timestamp)
  ) ELSE from_iso8601_timestamp(event_timestamp) END AS event_timestamp_utc, 
  platform, 
  country, 
  NOT is_utc AS was_timezone_fixed 
FROM 
  events;

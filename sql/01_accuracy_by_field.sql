-- How often did the AI read each field correctly?
SELECT field,
       COUNT(*)                                             AS readings,
       AVG(CASE WHEN ai_value = actual_value THEN 1.0 ELSE 0 END) AS accuracy
FROM field_readings
JOIN referrals USING (referral_id)
GROUP BY field
ORDER BY accuracy;

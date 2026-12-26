-- The same fields, split by scan quality. An overall pass can hide a failure here.
SELECT field, scan_quality,
       COUNT(*)                                             AS readings,
       AVG(CASE WHEN ai_value = actual_value THEN 1.0 ELSE 0 END) AS accuracy
FROM field_readings
JOIN referrals USING (referral_id)
GROUP BY field, scan_quality
ORDER BY field, scan_quality;

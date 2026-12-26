-- A referral is clean only if every one of its fields is right.
WITH per_referral AS (
  SELECT referral_id, scan_quality,
         SUM(CASE WHEN ai_value = actual_value THEN 0 ELSE 1 END) AS wrong_fields
  FROM field_readings
  JOIN referrals USING (referral_id)
  GROUP BY referral_id, scan_quality
)
SELECT scan_quality,
       COUNT(*)                                                AS referrals,
       AVG(CASE WHEN wrong_fields = 0 THEN 1.0 ELSE 0 END)     AS fully_correct,
       SUM(wrong_fields)                                       AS wrong_fields
FROM per_referral
GROUP BY scan_quality
ORDER BY fully_correct DESC;

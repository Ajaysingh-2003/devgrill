-- Instant payouts go live for the five launch merchants.
UPDATE payout_flags SET fast = true, updated_at = now() WHERE merchant_id BETWEEN 9001 AND 9005;

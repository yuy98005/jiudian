-- Read-only group-1 preflight. Emit counts only, never identities or amounts.
-- Only an unchanged, single-group snapshot can be replayed from ungrouped logs.
WITH snapshots AS (
    SELECT c.*, count(*) OVER (PARTITION BY member_id) AS groups
    FROM account_credit c
), comparison AS (
    SELECT a.member_level, a.money_type, a.credit, a.balance, c.amount,
           c.balance AS opening, c.member_id IS NOT NULL AS has_snapshot,
           a.credit_reset_day IS DISTINCT FROM c.credit_reset_day AS reset_diff,
           CASE
               WHEN c.member_id IS NULL THEN 'missing_group_1'
               WHEN c.groups > 1 THEN 'multiple_groups'
               WHEN c.updated_at <> c.created_at THEN 'modified_snapshot'
               WHEN l.same_time THEN 'ambiguous_timestamp'
               WHEN c.balance + coalesce(l.delta, 0) <> a.balance THEN 'unexplained'
               WHEN c.balance <> a.balance THEN 'explained_by_logs'
               ELSE 'matched'
           END AS result
    FROM accounts a
    LEFT JOIN snapshots c ON c.member_id = a.member_id AND c.balance_group = 1
    LEFT JOIN LATERAL (
        SELECT bool_or(b.created_at = c.created_at) AS same_time,
               sum(b.amount) FILTER (WHERE b.created_at > c.created_at) AS delta
        FROM balance_logs b
        WHERE b.member_id = c.member_id AND b.created_at >= c.created_at
    ) l ON true
)
SELECT member_level, money_type, result, count(*) AS accounts,
       count(*) FILTER (WHERE credit = 0) AS zero_credit,
       count(*) FILTER (WHERE has_snapshot AND credit <> amount) AS credit_diffs,
       count(*) FILTER (WHERE has_snapshot AND balance <> opening) AS balance_diffs,
       count(*) FILTER (WHERE has_snapshot AND reset_diff) AS reset_diffs
FROM comparison
GROUP BY member_level, money_type, result
ORDER BY member_level, money_type, result;

-- dedicatee_level_role_strings: dedication and addressee role words inside agent names, per sector, path and
-- word, for the dedicatee work-vs-item question of mocho freeze item edm:Agent (2026-11-30).
-- path: shortcut = ProvidedCHO creator / contributor / dcPublisher value; agent_node = Agent prefLabel (event
-- participants and shortcut targets alike). The two paths often hold the same agent, so never add them up.
-- role_word: the whole word around widmung | dedik | dedic | dedica | adressat | zueign | gewidm | empfänger |
-- empf. (case-insensitive, lower-cased); role_group: dedicatee, dedicator, addressee/recipient, other.
WITH vals AS (
    SELECT sector, obj_id, label,
           CASE WHEN class = 'Agent' THEN 'agent_node' ELSE 'shortcut' END AS path
    FROM statements
    WHERE label IS NOT NULL
      AND ((class = 'ProvidedCHO' AND property IN ('creator', 'contributor', 'dcPublisher'))
           OR (class = 'Agent' AND property = 'prefLabel'))
      AND regexp_matches(label, '(?i)widmung|dedik|dedic|adressat|zueign|gewidm|empfänger|empf\.')
),
words AS (
    SELECT sector, obj_id, label, path,
           lower(regexp_extract(label, '(?i)([\p{L}]*(widmung|dedik|dedic|adressat|zueign|gewidm|empfänger|empf\.)[\p{L}]*\.?)', 1)) AS role_word
    FROM vals
)
SELECT sector, path, role_word,
       CASE WHEN regexp_matches(role_word, 'dedikator|dedicator|widmende|widmungsschreib') THEN 'dedicator'
            WHEN regexp_matches(role_word, 'widmungsempf|widmungsnehm|widmungsträger|dedikationsempf|dedicatee|^d?empf\.$|gewidm|dedicated|^widmung$') THEN 'dedicatee'
            WHEN regexp_matches(role_word, 'adressat|empfänger|addressee|recipient') THEN 'addressee_recipient'
            ELSE 'other' END AS role_group,
       count(DISTINCT obj_id) AS n_records, count(*) AS n_values, min(label) AS example_label
FROM words
GROUP BY ALL
ORDER BY sector, path, n_records DESC

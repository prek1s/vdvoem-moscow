SET search_path=vdvoem,pg_catalog;
SELECT категория, count(*) AS идей FROM идея WHERE порядок>=0 GROUP BY категория ORDER BY категория;
SELECT код_источника, count(*) AS сеансов, min(начало), max(начало)
FROM событие GROUP BY код_источника;
SELECT и.место, р.цена, р.рейтинг, т.упоминания,
  и.приоритет + р.рейтинг + 0.1 * least(т.упоминания,3) AS балл
FROM идея и JOIN ресторан р USING (код_идеи)
JOIN тема т USING (код_идеи) WHERE т.название='Атмосфера' ORDER BY балл DESC;
SELECT вид, count(*), min(цена), max(цена) FROM точка WHERE порядок>=0 GROUP BY вид;
SELECT count(*) AS встреч FROM встреча;
SELECT count(*) AS остановок FROM остановка;

-- PostgreSQL. Публичный каталог и изолированные личные списки.
CREATE SCHEMA IF NOT EXISTS vdvoem;
SET search_path=vdvoem,pg_catalog;
CREATE TABLE IF NOT EXISTS идея (
 код_идеи text PRIMARY KEY, порядок integer NOT NULL UNIQUE,
 название text NOT NULL, место text NOT NULL, адрес text NOT NULL,
 категория text NOT NULL, настроения text[] NOT NULL,
 цена integer CHECK(цена>=0), минут integer NOT NULL CHECK(минут>0),
 начать_до time NOT NULL, описание text NOT NULL, ссылка text NOT NULL,
 фото integer NOT NULL, приоритет integer NOT NULL, выходные integer[] NOT NULL,
 месяцы integer[] NOT NULL
);
CREATE TABLE IF NOT EXISTS источник (
 код_источника text PRIMARY KEY, ссылка text NOT NULL UNIQUE, обновлён timestamp NOT NULL
);
CREATE TABLE IF NOT EXISTS ресторан (
 код_идеи text PRIMARY KEY REFERENCES идея,
 код_источника text NOT NULL UNIQUE REFERENCES источник,
 рейтинг numeric(4,2) NOT NULL CHECK(рейтинг BETWEEN 0 AND 10),
 цена integer NOT NULL CHECK(цена>=0), всего integer NOT NULL,
 изучено integer NOT NULL CHECK(изучено BETWEEN 0 AND всего)
);
CREATE TABLE IF NOT EXISTS тема (
 код_идеи text REFERENCES ресторан ON DELETE CASCADE,
 название text, упоминания integer NOT NULL CHECK(упоминания>=0),
 PRIMARY KEY(код_идеи,название)
);
CREATE TABLE IF NOT EXISTS событие (
 код_источника text REFERENCES источник, ссылка text, начало timestamp,
 программа text NOT NULL, цена integer CHECK(цена>=0), сцена text,
 выезд boolean, условия text, PRIMARY KEY(код_источника,ссылка,начало)
);
CREATE INDEX IF NOT EXISTS афиша_по_времени ON событие(начало);
CREATE TABLE IF NOT EXISTS точка (
 код_точки text PRIMARY KEY, порядок integer NOT NULL UNIQUE, название text NOT NULL,
 вид text NOT NULL, широта float8 NOT NULL, долгота float8 NOT NULL,
 цена integer NOT NULL CHECK(цена>=0), минут integer NOT NULL CHECK(минут>0),
 свойства jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS карточка (
 профиль uuid, код_карточки text, название text NOT NULL, подробности jsonb NOT NULL,
 PRIMARY KEY(профиль,код_карточки)
);
CREATE TABLE IF NOT EXISTS избранное (
 профиль uuid, код_карточки text, порядок integer NOT NULL,
 PRIMARY KEY(профиль,код_карточки), UNIQUE(профиль,порядок),
 FOREIGN KEY(профиль,код_карточки) REFERENCES карточка ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS встреча (
 профиль uuid, код_карточки text, начало timestamp,
 PRIMARY KEY(профиль,код_карточки,начало),
 FOREIGN KEY(профиль,код_карточки) REFERENCES карточка ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS остановка (
 профиль uuid, код_карточки text, номер integer CHECK(номер>0),
 код_точки text NOT NULL REFERENCES точка, 
 PRIMARY KEY(профиль,код_карточки,номер),
 FOREIGN KEY(профиль,код_карточки) REFERENCES карточка ON DELETE CASCADE
);

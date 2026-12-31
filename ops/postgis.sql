-- Run with psql against Discovery only, outside a transaction.
\set ON_ERROR_STOP on
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE INDEX CONCURRENTLY IF NOT EXISTS open_listing_geography
ON api_listing USING gist ((ST_SetSRID(ST_MakePoint(longitude, latitude),4326)::geography))
WHERE closed_at IS NULL;
ANALYZE api_listing;

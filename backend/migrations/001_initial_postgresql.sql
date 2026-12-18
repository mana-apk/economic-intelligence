CREATE TABLE observations (
	category VARCHAR(40) NOT NULL, 
	metric VARCHAR(100) NOT NULL, 
	source VARCHAR(128) NOT NULL, 
	date VARCHAR(40) NOT NULL, 
	en VARCHAR(200) NOT NULL, 
	fa VARCHAR(200) NOT NULL, 
	unit VARCHAR(50) NOT NULL, 
	value FLOAT NOT NULL, 
	received VARCHAR(40) NOT NULL, 
	published VARCHAR(40), 
	validation VARCHAR(40) NOT NULL, 
	PRIMARY KEY (category, metric, source, date)
);

CREATE INDEX ix_observations_metric_date ON observations (metric, date);

CREATE TABLE records (
	kind VARCHAR(40) NOT NULL, 
	id VARCHAR(128) NOT NULL, 
	owner VARCHAR(128) NOT NULL, 
	payload TEXT NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (kind, id)
);

CREATE INDEX ix_records_kind_owner ON records (kind, owner);

CREATE INDEX ix_records_owner ON records (owner);

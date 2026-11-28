-- 西藏大学校园智能问答 schema (MySQL 8.0, utf8mb4)
-- Generated from SQLAlchemy metadata; runtime also uses create_all + additive migrations.
CREATE DATABASE IF NOT EXISTS smart_qa CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE smart_qa;

-- chat_sessions
CREATE TABLE chat_sessions (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	public_id VARCHAR(40) NOT NULL, 
	user_id VARCHAR(64) NOT NULL, 
	title VARCHAR(160) NOT NULL, 
	channel VARCHAR(32) NOT NULL, 
	message_count INTEGER NOT NULL, 
	extra JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_chat_sessions_created_at ON chat_sessions (created_at);
CREATE INDEX ix_chat_sessions_user_id ON chat_sessions (user_id);
CREATE UNIQUE INDEX ix_chat_sessions_public_id ON chat_sessions (public_id);
CREATE INDEX ix_chat_sessions_user_created ON chat_sessions (user_id, created_at);

-- knowledge_documents
CREATE TABLE knowledge_documents (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	public_id VARCHAR(40) NOT NULL, 
	title VARCHAR(220) NOT NULL, 
	category VARCHAR(64) NOT NULL, 
	source_type VARCHAR(32) NOT NULL, 
	source_url VARCHAR(600), 
	version VARCHAR(32) NOT NULL, 
	checksum VARCHAR(64) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	description TEXT, 
	extra JSON NOT NULL, 
	created_at DATETIME NOT NULL, 
	updated_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE UNIQUE INDEX ix_knowledge_documents_public_id ON knowledge_documents (public_id);
CREATE INDEX ix_knowledge_documents_status ON knowledge_documents (status);
CREATE INDEX ix_knowledge_documents_checksum ON knowledge_documents (checksum);
CREATE INDEX ix_knowledge_documents_status_category ON knowledge_documents (status, category);
CREATE INDEX ix_knowledge_documents_category ON knowledge_documents (category);

-- chat_messages
CREATE TABLE chat_messages (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	session_id BIGINT NOT NULL, 
	`role` VARCHAR(16) NOT NULL, 
	content LONGTEXT NOT NULL, 
	intent VARCHAR(48), 
	intent_label VARCHAR(64), 
	confidence FLOAT, 
	structured JSON, 
	citations JSON, 
	needs_human BOOL NOT NULL, 
	answer_state VARCHAR(32), 
	temperature FLOAT, 
	latency_ms INTEGER, 
	model VARCHAR(80), 
	request_id VARCHAR(48), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(session_id) REFERENCES chat_sessions (id) ON DELETE CASCADE
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_chat_messages_created_at ON chat_messages (created_at);
CREATE INDEX ix_chat_messages_session_created ON chat_messages (session_id, created_at);
CREATE INDEX ix_chat_messages_session_id ON chat_messages (session_id);
CREATE INDEX ix_chat_messages_intent ON chat_messages (intent);
CREATE INDEX ix_chat_messages_request_id ON chat_messages (request_id);

-- knowledge_chunks
CREATE TABLE knowledge_chunks (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	document_id BIGINT NOT NULL, 
	chunk_index INTEGER NOT NULL, 
	heading VARCHAR(220), 
	content LONGTEXT NOT NULL, 
	token_count INTEGER NOT NULL, 
	keywords JSON, 
	embedding JSON, 
	extra JSON, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_knowledge_chunk_document_index UNIQUE (document_id, chunk_index), 
	FOREIGN KEY(document_id) REFERENCES knowledge_documents (id) ON DELETE CASCADE
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_knowledge_chunks_document_id ON knowledge_chunks (document_id);
CREATE INDEX ix_knowledge_chunks_document ON knowledge_chunks (document_id);

-- feedback
CREATE TABLE feedback (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	message_id BIGINT NOT NULL, 
	session_id BIGINT NOT NULL, 
	rating INTEGER NOT NULL, 
	reason VARCHAR(64), 
	comment TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_feedback_message UNIQUE (message_id), 
	FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE CASCADE, 
	FOREIGN KEY(session_id) REFERENCES chat_sessions (id) ON DELETE CASCADE
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_feedback_message_id ON feedback (message_id);
CREATE INDEX ix_feedback_session_id ON feedback (session_id);
CREATE INDEX ix_feedback_created ON feedback (created_at);

-- intent_records
CREATE TABLE intent_records (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	session_id BIGINT NOT NULL, 
	message_id BIGINT, 
	intent VARCHAR(48) NOT NULL, 
	label VARCHAR(64) NOT NULL, 
	confidence FLOAT NOT NULL, 
	method VARCHAR(24) NOT NULL, 
	reason TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(session_id) REFERENCES chat_sessions (id) ON DELETE CASCADE, 
	FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE SET NULL
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_intent_records_intent ON intent_records (intent);
CREATE INDEX ix_intent_records_intent_created ON intent_records (intent, created_at);
CREATE INDEX ix_intent_records_message_id ON intent_records (message_id);
CREATE INDEX ix_intent_records_session_id ON intent_records (session_id);

-- message_citations
CREATE TABLE message_citations (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	message_id BIGINT NOT NULL, 
	chunk_id BIGINT, 
	document_id BIGINT, 
	marker INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	snippet TEXT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(message_id) REFERENCES chat_messages (id) ON DELETE CASCADE, 
	FOREIGN KEY(chunk_id) REFERENCES knowledge_chunks (id) ON DELETE SET NULL, 
	FOREIGN KEY(document_id) REFERENCES knowledge_documents (id) ON DELETE SET NULL
)CHARSET=utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE INDEX ix_message_citations_message_id ON message_citations (message_id);
CREATE INDEX ix_message_citations_document ON message_citations (document_id);
CREATE INDEX ix_message_citations_message ON message_citations (message_id);


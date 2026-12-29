-- Run on resume_agent_app after the earlier migrations.
USE resume_agent_app;

CREATE TABLE IF NOT EXISTS chat_attachments (
  id INT NOT NULL AUTO_INCREMENT,
  conversation_id INT NOT NULL,
  message_id INT NOT NULL,
  filename VARCHAR(255) NOT NULL,
  extracted_text LONGTEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_chat_attachments_conversation_id (conversation_id),
  KEY ix_chat_attachments_message_id (message_id),
  CONSTRAINT fk_chat_attachments_conversation FOREIGN KEY (conversation_id) REFERENCES conversations (id) ON DELETE CASCADE,
  CONSTRAINT fk_chat_attachments_message FOREIGN KEY (message_id) REFERENCES messages (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS tool_executions (
  id INT NOT NULL AUTO_INCREMENT,
  message_id INT NOT NULL,
  step INT NOT NULL,
  tool_name VARCHAR(100) NOT NULL,
  status VARCHAR(20) NOT NULL,
  duration_ms INT NOT NULL,
  input_summary TEXT NOT NULL,
  output_summary TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY ix_tool_executions_message_id (message_id),
  CONSTRAINT fk_tool_executions_message FOREIGN KEY (message_id) REFERENCES messages (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

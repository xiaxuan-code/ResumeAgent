-- Run once on an existing resume_agent_app database to persist ReAct tool traces.
USE resume_agent_app;
ALTER TABLE messages ADD COLUMN trace JSON NULL;

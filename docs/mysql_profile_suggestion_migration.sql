-- Run once on an existing resume_agent_app database.
USE resume_agent_app;
ALTER TABLE messages ADD COLUMN profile_suggestion JSON NULL;

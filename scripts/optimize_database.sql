-- Performance indexes for agent tables

CREATE INDEX IF NOT EXISTS idx_conversations_user_created
  ON agent_conversations(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_conversations_session_created
  ON agent_conversations(session_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_conversations_tools
  ON agent_conversations USING gin(selected_tools);

CREATE INDEX IF NOT EXISTS idx_trust_user_auto
  ON user_tool_trust(user_id, auto_trust)
  WHERE auto_trust = true;

CREATE INDEX IF NOT EXISTS idx_mcp_tools_status_name
  ON mcp_tools(status, name);

-- Daily metrics materialized view
CREATE MATERIALIZED VIEW IF NOT EXISTS agent_metrics_daily AS
SELECT
  DATE_TRUNC('day', created_at) AS date,
  COUNT(*) AS total_queries,
  COUNT(DISTINCT user_id) AS unique_users,
  jsonb_object_agg(tool, tool_count) AS tool_usage
FROM (
  SELECT
    created_at,
    user_id,
    jsonb_array_elements_text(selected_tools) AS tool,
    COUNT(*) AS tool_count
  FROM agent_conversations
  WHERE created_at > NOW() - INTERVAL '30 days'
  GROUP BY created_at, user_id, tool
) sub
GROUP BY date
ORDER BY date DESC;

CREATE OR REPLACE FUNCTION refresh_agent_metrics()
RETURNS void AS $$
BEGIN
  REFRESH MATERIALIZED VIEW agent_metrics_daily;
END;
$$ LANGUAGE plpgsql;

COMMENT ON MATERIALIZED VIEW agent_metrics_daily IS 'Daily agent usage metrics (refresh hourly)';

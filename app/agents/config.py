"""
UltraEvolve 超体网 - Agents 模块配置
"""

# === 工具配置 ===
TOOL_TIMEOUT: int = 120  # Tool execution timeout (seconds)
TOOL_MAX_RETRIES: int = 2  # Tool retry count

# === Head-Agent 配置 ===
MAX_ITERATIONS: int = 5  # Max iterations
REQUIRE_CONFIRMATION: bool = True  # Phase 0: Require human confirmation

# === 品牌配置 ===
BRAND_NAME_EN: str = "UltraEvolve"
BRAND_NAME_ZH: str = "UltraEvolve"
BRAND_SLOGAN: str = "AI-Native Evolution Platform for Super-Individuals"

# Open Source Stack (Default)

目标：每个模块至少一个高星开源组件作为核心能力，其他候选作为可切换/备用。

## 文献（默认：Semantic Scholar + OpenAlex）
- 默认：danielnsilva/semanticscholar（Semantic Scholar API client）
- 备选：lukasschwab/arxiv.py（arXiv API client）
- 数据源：OpenAlex API（HTTP 接入）
- 集成：已在文献管线中加入 Semantic Scholar + OpenAlex（可用 feature flag 开关）

## 教职（默认：Crawl4AI + feedparser）
- 默认：unclecode/crawl4ai（JS/动态页面抓取）
- 默认：kurtmckee/feedparser（RSS 解析）
- 备选：scrapy/scrapy（通用爬虫框架）
- 集成：已在教职管线中使用 Crawl4AI 作为 listing 抓取优先级

## 专利（默认：PatentsView API）
- 默认：PatentsView/PatentsView-APIWrapper（对应 PatentsView API）
- 备选：ip-tools/python-epo-ops-client（EPO OPS）
- 备选：ip-tools/uspto-opendata-python（USPTO Open Data）
- 集成：PatentsView + USPTO PEDS 已接入，EPO OPS 已接线（均可用 feature flag 开关）

## 路线（默认：LangGraph）
- 默认：langchain-ai/langgraph
- 备选：crewAIInc/crewAI
- 备选：microsoft/autogen
- 集成：已切换到 LangGraph 编排（可用 feature flag 回退）

## 目录约定
- 代码引用：app/services/*
- 供应商/源：app/provider_registry.py + feature flags
- 开源仓库存放：external/open_source/{literature|jobs|patents|roadmap|shared|archives}

"""
简单的 Crawl4AI 使用示例
用于快速测试和学习
"""

import asyncio
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

async def basic_crawl():
    """基础爬取示例"""
    print("🚀 开始基础爬取示例...\n")
    
    async with AsyncWebCrawler(headless=True) as crawler:
        # 爬取一个简单的网页
        result = await crawler.arun(url="https://www.example.com")
        
        if result.success:
            print("✅ 爬取成功!")
            print(f"\n📄 Markdown 内容:\n{result.markdown}\n")
        else:
            print(f"❌ 爬取失败: {result.error_message}")

async def crawl_with_config():
    """带配置的爬取示例"""
    print("🚀 开始配置化爬取示例...\n")
    
    async with AsyncWebCrawler(
        browser_type="chromium",
        headless=True,
        verbose=True
    ) as crawler:
        # 配置爬取参数
        config = CrawlerRunConfig(
            word_count_threshold=10,
            remove_overlay_elements=True,
        )
        
        # 爬取新闻网站
        result = await crawler.arun(
            url="https://www.bbc.com/news",
            config=config
        )
        
        if result.success:
            print("✅ 爬取成功!")
            print(f"内容长度: {len(result.markdown)} 字符")
            print(f"\n前500字符预览:\n{result.markdown[:500]}...")
        else:
            print(f"❌ 爬取失败: {result.error_message}")

if __name__ == "__main__":
    # 运行基础示例
    print("=" * 60)
    asyncio.run(basic_crawl())
    
    print("\n" + "=" * 60)
    # 运行配置化示例
    asyncio.run(crawl_with_config())
    print("=" * 60)

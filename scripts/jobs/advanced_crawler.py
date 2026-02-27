"""
高级职位爬虫 - 带LLM结构化提取
使用 OpenAI/其他 LLM 提取职位的结构化信息
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from crawl4ai.extraction_strategy import LLMExtractionStrategy
from pydantic import BaseModel, Field
from typing import List, Optional

# 配置输出目录
RESULTS_DIR = Path("results")
RESULTS_DIR.mkdir(exist_ok=True)


class JobPosting(BaseModel):
    """职位信息模型"""
    title: str = Field(..., description="职位标题")
    institution: str = Field(..., description="招聘机构/大学名称")
    location: str = Field(..., description="工作地点")
    department: Optional[str] = Field(None, description="院系/部门")
    deadline: Optional[str] = Field(None, description="申请截止日期")
    job_type: Optional[str] = Field(None, description="职位类型（如: Professor, Associate Professor）")
    description: Optional[str] = Field(None, description="职位简要描述")
    url: Optional[str] = Field(None, description="职位详情链接")


class JobListings(BaseModel):
    """职位列表"""
    jobs: List[JobPosting] = Field(..., description="职位列表")
    total_count: int = Field(..., description="职位总数")


async def crawl_with_llm_extraction(url: str, api_token: str = None):
    """
    使用 LLM 提取结构化职位信息
    
    Args:
        url: 要爬取的职位网站URL
        api_token: OpenAI API token (如果使用OpenAI)
    """
    print(f"🔍 使用 LLM 爬取: {url}\n")
    
    # 配置 LLM 提取策略
    extraction_strategy = LLMExtractionStrategy(
        provider="openai/gpt-4",  # 可以改为其他provider
        api_token=api_token,
        schema=JobListings.schema(),
        extraction_type="schema",
        instruction="""
        从这个学术职位网站中提取所有职位信息。
        对于每个职位，提取以下信息:
        - 职位标题
        - 招聘机构/大学
        - 工作地点
        - 院系/部门
        - 申请截止日期
        - 职位类型
        - 简要描述
        - 详情链接
        
        返回结构化的JSON格式数据。
        """
    )
    
    async with AsyncWebCrawler(
        browser_type="chromium",
        headless=True,
        verbose=True
    ) as crawler:
        config = CrawlerRunConfig(
            extraction_strategy=extraction_strategy,
            page_timeout=60000,
        )
        
        result = await crawler.arun(url=url, config=config)
        
        if result.success and result.extracted_content:
            print("✅ 提取成功!")
            
            # 解析提取的内容
            extracted_data = json.loads(result.extracted_content)
            
            # 保存结果
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = RESULTS_DIR / f"llm_extracted_{timestamp}.json"
            
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(extracted_data, f, ensure_ascii=False, indent=2)
            
            print(f"💾 结果已保存到: {output_file}")
            print(f"\n提取到 {extracted_data.get('total_count', 0)} 个职位")
            
            return extracted_data
        else:
            print(f"❌ 提取失败: {result.error_message}")
            return None


async def crawl_with_css_selector(url: str):
    """
    使用 CSS 选择器提取职位信息（无需 LLM）
    适合结构固定的网站
    """
    print(f"🔍 使用 CSS 选择器爬取: {url}\n")
    
    async with AsyncWebCrawler(
        browser_type="chromium",
        headless=True,
        verbose=True
    ) as crawler:
        config = CrawlerRunConfig(
            page_timeout=60000,
            wait_for="body",
            css_selector=".job-listing, .position, .vacancy",  # 根据实际网站调整
        )
        
        result = await crawler.arun(url=url, config=config)
        
        if result.success:
            print("✅ 爬取成功!")
            print(f"内容长度: {len(result.markdown)} 字符")
            
            # 保存结果
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = RESULTS_DIR / f"css_extracted_{timestamp}.md"
            
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(result.markdown)
            
            print(f"💾 结果已保存到: {output_file}")
            
            return result.markdown
        else:
            print(f"❌ 爬取失败: {result.error_message}")
            return None


def main():
    """主函数"""
    print("=" * 80)
    print("🎓 高级学术职位爬虫")
    print("=" * 80)
    print("\n选择提取方式:")
    print("1. 使用 LLM 提取结构化数据 (需要 API key)")
    print("2. 使用 CSS 选择器提取 (无需 API)")
    
    choice = input("\n请选择 (1-2): ").strip()
    url = input("请输入职位网站 URL: ").strip()
    
    if not url:
        print("❌ URL 不能为空")
        return
    
    if choice == "1":
        api_token = input("请输入 OpenAI API Token (或按回车跳过): ").strip()
        if not api_token:
            print("⚠️  未提供 API Token，将使用默认配置")
            api_token = None
        
        asyncio.run(crawl_with_llm_extraction(url, api_token))
    
    elif choice == "2":
        asyncio.run(crawl_with_css_selector(url))
    
    else:
        print("❌ 无效选择")


if __name__ == "__main__":
    main()

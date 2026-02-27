#!/usr/bin/env python3
"""
快速职位爬虫 - 支持生成Excel表格
直接输入网址或关键词，自动爬取并生成Excel报告
"""

import asyncio
import re
from datetime import datetime
from pathlib import Path
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode
import pandas as pd

# 配置
RESULTS_DIR = Path("results")
RESULTS_DIR.mkdir(exist_ok=True)

# 预设的职位网站模板
JOB_SEARCH_URLS = {
    "uk": {
        "jobs.ac.uk": "https://www.jobs.ac.uk/search/?keywords={keyword}&locations=UK",
        "times_he": "https://www.timeshighereducation.com/unijobs/en-gb/listings/academic/?keywords={keyword}",
    },
    "nordic": {
        "academicwork": "https://www.academicwork.com/jobs?search={keyword}",
        "euraxess": "https://www.euraxess.se/jobs/search?keywords={keyword}",
    },
    "usa": {
        "higheredjobs": "https://www.higheredjobs.com/search/advanced_action.cfm?JobCat=27&Keyword={keyword}",
        "chronicle": "https://chroniclevitae.com/job_search?job_search%5Bkeywords%5D={keyword}",
    },
    "international": {
        "academicjobs": "https://www.academicjobsonline.org/ajo",
        "nature": "https://www.nature.com/naturecareers/jobs/search?text={keyword}",
        "science": "https://www.science.org/careers/search?search_type=jobs&keywords={keyword}",
    }
}


async def crawl_url(url: str, site_name: str = "Website") -> dict:
    """
    爬取单个URL并返回结果
    """
    print(f"\n🔍 正在爬取: {site_name}")
    print(f"   URL: {url}")
    
    try:
        async with AsyncWebCrawler(
            browser_type="chromium",
            headless=True,
            verbose=False
        ) as crawler:
            config = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,
                page_timeout=60000,
                wait_for="body",
                remove_overlay_elements=True,
            )
            
            result = await crawler.arun(url=url, config=config)
            
            if result.success:
                print(f"   ✅ 成功 - {len(result.markdown)} 字符")
                
                # 提取链接信息
                all_links = []
                for link_type, links in result.links.items():
                    if isinstance(links, list):
                        all_links.extend(links)
                
                return {
                    "网站名称": site_name,
                    "URL": url,
                    "状态": "成功",
                    "内容长度": len(result.markdown),
                    "链接数量": len(all_links),
                    "爬取时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "内容预览": result.markdown[:500],
                    "完整内容": result.markdown,
                    "所有链接": all_links,
                }
            else:
                print(f"   ❌ 失败: {result.error_message}")
                return {
                    "网站名称": site_name,
                    "URL": url,
                    "状态": "失败",
                    "错误信息": result.error_message,
                    "爬取时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
    except Exception as e:
        print(f"   ❌ 异常: {str(e)}")
        return {
            "网站名称": site_name,
            "URL": url,
            "状态": "异常",
            "错误信息": str(e),
            "爬取时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }


async def search_jobs_by_keyword(keyword: str, regions: list = None):
    """
    通过关键词搜索职位
    """
    if regions is None:
        regions = ["uk", "nordic", "usa", "international"]
    
    print(f"\n{'='*80}")
    print(f"🔍 搜索关键词: {keyword}")
    print(f"📍 搜索地区: {', '.join(regions)}")
    print(f"{'='*80}")
    
    results = []
    
    for region in regions:
        if region not in JOB_SEARCH_URLS:
            continue
            
        print(f"\n🌍 搜索 {region.upper()} 职位...")
        
        for site_name, url_template in JOB_SEARCH_URLS[region].items():
            url = url_template.format(keyword=keyword)
            result = await crawl_url(url, f"{region.upper()} - {site_name}")
            result["地区"] = region.upper()
            result["关键词"] = keyword
            results.append(result)
            await asyncio.sleep(2)  # 礼貌性延迟
    
    return results


async def crawl_custom_urls(urls: list):
    """
    爬取自定义URL列表
    """
    print(f"\n{'='*80}")
    print(f"🔍 爬取 {len(urls)} 个自定义URL")
    print(f"{'='*80}")
    
    results = []
    
    for i, url in enumerate(urls, 1):
        result = await crawl_url(url, f"自定义网站 {i}")
        result["地区"] = "自定义"
        result["关键词"] = "N/A"
        results.append(result)
        await asyncio.sleep(2)
    
    return results


def save_to_excel(results: list, filename: str = None):
    """
    保存结果到Excel表格
    """
    if not results:
        print("⚠️  没有数据可保存")
        return None
    
    # 创建DataFrame
    df_summary = pd.DataFrame([{
        "网站名称": r.get("网站名称", ""),
        "地区": r.get("地区", ""),
        "关键词": r.get("关键词", ""),
        "URL": r.get("URL", ""),
        "状态": r.get("状态", ""),
        "内容长度": r.get("内容长度", 0),
        "链接数量": r.get("链接数量", 0),
        "爬取时间": r.get("爬取时间", ""),
        "错误信息": r.get("错误信息", ""),
    } for r in results])
    
    # 创建详细内容DataFrame
    df_content = pd.DataFrame([{
        "网站名称": r.get("网站名称", ""),
        "URL": r.get("URL", ""),
        "状态": r.get("状态", ""),
        "内容预览": r.get("内容预览", ""),
    } for r in results])
    
    # 生成文件名
    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"job_results_{timestamp}.xlsx"
    
    filepath = RESULTS_DIR / filename
    
    # 保存到Excel
    with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
        df_summary.to_excel(writer, sheet_name='汇总', index=False)
        df_content.to_excel(writer, sheet_name='内容预览', index=False)
        
        # 如果有成功的结果，创建链接表
        successful_results = [r for r in results if r.get("状态") == "成功" and r.get("所有链接")]
        if successful_results:
            all_links_data = []
            for r in successful_results:
                for link in r.get("所有链接", [])[:100]:  # 限制每个网站100个链接
                    all_links_data.append({
                        "来源网站": r.get("网站名称", ""),
                        "链接": link
                    })
            
            if all_links_data:
                df_links = pd.DataFrame(all_links_data)
                df_links.to_excel(writer, sheet_name='提取的链接', index=False)
    
    print(f"\n✅ Excel文件已保存: {filepath}")
    print(f"📊 包含 {len(results)} 条记录")
    
    # 同时保存Markdown报告
    md_filename = filepath.stem + ".md"
    md_filepath = RESULTS_DIR / md_filename
    
    with open(md_filepath, "w", encoding="utf-8") as f:
        f.write(f"# 职位爬取报告\n\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write(f"## 汇总统计\n\n")
        f.write(f"- 总爬取数: {len(results)}\n")
        f.write(f"- 成功: {sum(1 for r in results if r.get('状态') == '成功')}\n")
        f.write(f"- 失败: {sum(1 for r in results if r.get('状态') != '成功')}\n\n")
        
        f.write(f"## 详细结果\n\n")
        for r in results:
            f.write(f"### {r.get('网站名称', 'Unknown')}\n\n")
            f.write(f"- **URL**: {r.get('URL', '')}\n")
            f.write(f"- **状态**: {r.get('状态', '')}\n")
            f.write(f"- **时间**: {r.get('爬取时间', '')}\n")
            
            if r.get("状态") == "成功":
                f.write(f"- **内容长度**: {r.get('内容长度', 0)} 字符\n")
                f.write(f"- **链接数量**: {r.get('链接数量', 0)}\n")
                if r.get("内容预览"):
                    f.write(f"\n**内容预览**:\n```\n{r.get('内容预览', '')}\n```\n\n")
            else:
                f.write(f"- **错误**: {r.get('错误信息', '')}\n\n")
    
    print(f"📄 Markdown报告已保存: {md_filepath}")
    
    return filepath


async def main():
    """主程序"""
    print("\n" + "="*80)
    print("🎓 快速职位爬虫 - Excel生成器")
    print("="*80)
    
    print("\n请选择操作模式:")
    print("1. 通过关键词搜索职位（自动搜索多个网站）")
    print("2. 爬取自定义URL列表")
    print("3. 爬取单个URL（快速测试）")
    
    choice = input("\n请选择 (1-3): ").strip()
    
    results = []
    
    if choice == "1":
        # 关键词搜索
        keyword = input("\n请输入搜索关键词（如: professor, lecturer）: ").strip()
        if not keyword:
            keyword = "professor"
            print(f"使用默认关键词: {keyword}")
        
        print("\n选择搜索地区:")
        print("1. 全部地区（英国+北欧+美国+国际）")
        print("2. 仅英国")
        print("3. 仅北欧")
        print("4. 仅美国")
        print("5. 仅国际")
        
        region_choice = input("\n请选择 (1-5): ").strip()
        
        region_map = {
            "1": ["uk", "nordic", "usa", "international"],
            "2": ["uk"],
            "3": ["nordic"],
            "4": ["usa"],
            "5": ["international"],
        }
        
        regions = region_map.get(region_choice, ["uk", "nordic", "usa", "international"])
        
        results = await search_jobs_by_keyword(keyword, regions)
        
    elif choice == "2":
        # 自定义URL列表
        print("\n请输入要爬取的URL（每行一个，输入空行结束）:")
        urls = []
        while True:
            url = input().strip()
            if not url:
                break
            urls.append(url)
        
        if urls:
            results = await crawl_custom_urls(urls)
        else:
            print("❌ 没有输入URL")
            return
            
    elif choice == "3":
        # 单个URL测试
        url = input("\n请输入要测试的URL: ").strip()
        if url:
            result = await crawl_url(url, "测试网站")
            result["地区"] = "测试"
            result["关键词"] = "N/A"
            results = [result]
            
            # 显示结果
            print("\n" + "="*80)
            print("📊 爬取结果")
            print("="*80)
            if result.get("状态") == "成功":
                print(f"✅ 成功!")
                print(f"内容长度: {result.get('内容长度', 0)} 字符")
                print(f"链接数量: {result.get('链接数量', 0)}")
                print(f"\n内容预览:\n{result.get('内容预览', '')[:500]}...")
            else:
                print(f"❌ 失败: {result.get('错误信息', '')}")
        else:
            print("❌ URL不能为空")
            return
    else:
        print("❌ 无效选择")
        return
    
    # 保存到Excel
    if results:
        print("\n" + "="*80)
        print("💾 保存结果")
        print("="*80)
        
        save_to_excel(results)
        
        print("\n" + "="*80)
        print("✨ 完成!")
        print("="*80)
        print(f"\n📁 结果保存在: {RESULTS_DIR.absolute()}")
        print("\n提示: Excel文件包含以下工作表:")
        print("  - 汇总: 所有网站的汇总信息")
        print("  - 内容预览: 爬取内容的预览")
        print("  - 提取的链接: 从网页中提取的所有链接（如果有）")


if __name__ == "__main__":
    asyncio.run(main())

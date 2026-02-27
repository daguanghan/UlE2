"""
学术职位爬虫 - Academic Job Position Crawler
专门用于爬取英国、北欧和美国的教授职位信息

使用说明:
1. 修改 JOB_SITES 字典中的网站URL
2. 运行: python scripts/jobs/academic_job_crawler.py
3. 结果将保存在 results 文件夹中
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from crawl4ai import AsyncWebCrawler, CrawlerRunConfig, CacheMode

# 配置输出目录
RESULTS_DIR = Path("results")
RESULTS_DIR.mkdir(exist_ok=True)

# 定义要爬取的职位网站
JOB_SITES = {
    # 英国职位网站
    "uk": [
        "https://www.jobs.ac.uk/search/?keywords=professor&locations=UK",
        "https://www.timeshighereducation.com/unijobs/en-gb/listings/academic/?keywords=professor",
    ],
    
    # 北欧职位网站
    "nordic": [
        "https://www.academicwork.com/jobs?search=professor&countries=sweden,norway,denmark,finland",
        "https://www.euraxess.se/jobs/search?keywords=professor",
    ],
    
    # 美国职位网站
    "usa": [
        "https://www.higheredjobs.com/faculty/search.cfm?JobCat=27",  # Professor positions
        "https://chroniclevitae.com/job_search?job_search%5Bkeywords%5D=professor",
    ],
}

# 额外的推荐网站
ADDITIONAL_SITES = {
    "international": [
        "https://www.academicjobsonline.org/ajo",
        "https://www.nature.com/naturecareers/jobs/search?text=professor",
        "https://www.science.org/careers/search?search_type=jobs&keywords=professor",
    ]
}


async def crawl_job_site(url: str, site_name: str) -> dict:
    """
    爬取单个职位网站
    
    Args:
        url: 网站URL
        site_name: 网站名称
        
    Returns:
        包含爬取结果的字典
    """
    print(f"\n🔍 正在爬取: {site_name}")
    print(f"   URL: {url}")
    
    try:
        async with AsyncWebCrawler(
            browser_type="chromium",
            headless=True,
            verbose=False
        ) as crawler:
            # 配置爬取参数
            config = CrawlerRunConfig(
                cache_mode=CacheMode.BYPASS,  # 不使用缓存，获取最新数据
                page_timeout=60000,  # 60秒超时
                wait_for="body",  # 等待body标签加载
                remove_overlay_elements=True,  # 移除覆盖元素（如弹窗）
            )
            
            # 执行爬取
            result = await crawler.arun(url=url, config=config)
            
            if result.success:
                print(f"   ✅ 成功爬取 {len(result.markdown)} 字符")
                return {
                    "site_name": site_name,
                    "url": url,
                    "status": "success",
                    "markdown": result.markdown[:5000],  # 保存前5000字符作为预览
                    "full_markdown": result.markdown,
                    "links": result.links,
                    "timestamp": datetime.now().isoformat(),
                }
            else:
                print(f"   ❌ 爬取失败: {result.error_message}")
                return {
                    "site_name": site_name,
                    "url": url,
                    "status": "failed",
                    "error": result.error_message,
                    "timestamp": datetime.now().isoformat(),
                }
                
    except Exception as e:
        print(f"   ❌ 发生异常: {str(e)}")
        return {
            "site_name": site_name,
            "url": url,
            "status": "error",
            "error": str(e),
            "timestamp": datetime.now().isoformat(),
        }


async def crawl_all_sites():
    """爬取所有配置的职位网站"""
    print("=" * 80)
    print("🎓 学术职位爬虫启动")
    print("=" * 80)
    
    all_results = {
        "uk": [],
        "nordic": [],
        "usa": [],
        "additional": [],
    }
    
    # 爬取英国职位
    print("\n🇬🇧 爬取英国职位网站...")
    for i, url in enumerate(JOB_SITES["uk"], 1):
        result = await crawl_job_site(url, f"UK Site {i}")
        all_results["uk"].append(result)
        await asyncio.sleep(2)  # 礼貌性等待
    
    # 爬取北欧职位
    print("\n🇸🇪 爬取北欧职位网站...")
    for i, url in enumerate(JOB_SITES["nordic"], 1):
        result = await crawl_job_site(url, f"Nordic Site {i}")
        all_results["nordic"].append(result)
        await asyncio.sleep(2)
    
    # 爬取美国职位
    print("\n🇺🇸 爬取美国职位网站...")
    for i, url in enumerate(JOB_SITES["usa"], 1):
        result = await crawl_job_site(url, f"USA Site {i}")
        all_results["usa"].append(result)
        await asyncio.sleep(2)
    
    # 保存结果
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 保存JSON格式
    json_file = RESULTS_DIR / f"job_results_{timestamp}.json"
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    print(f"\n💾 结果已保存到: {json_file}")
    
    # 保存Markdown格式报告
    md_file = RESULTS_DIR / f"job_report_{timestamp}.md"
    with open(md_file, "w", encoding="utf-8") as f:
        f.write(f"# 学术职位爬取报告\n\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        for region, results in all_results.items():
            f.write(f"\n## {region.upper()} 职位\n\n")
            for result in results:
                f.write(f"### {result['site_name']}\n")
                f.write(f"- URL: {result['url']}\n")
                f.write(f"- 状态: {result['status']}\n")
                if result['status'] == 'success':
                    f.write(f"- 内容预览:\n\n```\n{result['markdown']}\n```\n\n")
                else:
                    f.write(f"- 错误: {result.get('error', 'Unknown')}\n\n")
    
    print(f"📄 报告已保存到: {md_file}")
    
    # 打印统计
    print("\n" + "=" * 80)
    print("📊 爬取统计")
    print("=" * 80)
    for region, results in all_results.items():
        success_count = sum(1 for r in results if r['status'] == 'success')
        total_count = len(results)
        print(f"{region.upper()}: {success_count}/{total_count} 成功")
    
    return all_results


async def crawl_single_url(url: str):
    """
    爬取单个URL - 用于快速测试
    
    Args:
        url: 要爬取的URL
    """
    print(f"🔍 测试爬取: {url}\n")
    
    async with AsyncWebCrawler(
        browser_type="chromium",
        headless=True,
        verbose=True
    ) as crawler:
        config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=60000,
            wait_for="body",
        )
        
        result = await crawler.arun(url=url, config=config)
        
        if result.success:
            print(f"\n✅ 成功!")
            print(f"内容长度: {len(result.markdown)} 字符")
            print(f"\n内容预览:\n{result.markdown[:500]}...")
            
            # 保存到文件
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = RESULTS_DIR / f"test_{timestamp}.md"
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(result.markdown)
            print(f"\n💾 完整内容已保存到: {output_file}")
        else:
            print(f"\n❌ 失败: {result.error_message}")


def main():
    """主函数"""
    print("\n" + "=" * 80)
    print("🎓 学术职位爬虫工具")
    print("=" * 80)
    print("\n选择模式:")
    print("1. 爬取所有配置的职位网站")
    print("2. 测试单个URL")
    print("3. 查看配置的网站列表")
    
    choice = input("\n请选择 (1-3): ").strip()
    
    if choice == "1":
        asyncio.run(crawl_all_sites())
    elif choice == "2":
        url = input("\n请输入要测试的URL: ").strip()
        if url:
            asyncio.run(crawl_single_url(url))
        else:
            print("❌ URL不能为空")
    elif choice == "3":
        print("\n" + "=" * 80)
        print("📋 已配置的职位网站")
        print("=" * 80)
        
        for region, urls in JOB_SITES.items():
            print(f"\n{region.upper()}:")
            for i, url in enumerate(urls, 1):
                print(f"  {i}. {url}")
        
        print("\n额外推荐网站:")
        for i, url in enumerate(ADDITIONAL_SITES["international"], 1):
            print(f"  {i}. {url}")
    else:
        print("❌ 无效选择")


if __name__ == "__main__":
    main()

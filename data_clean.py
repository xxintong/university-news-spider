"""
多高校新闻爬虫 - 数据清洗模块 data_clean.py
配套 config.py + university_spider.py
处理：去重、文本净化、日期标准化、无效数据过滤、统计输出
"""
import re
import json
import os
from datetime import datetime
from collections import Counter
from urllib.parse import urlparse

# 目录配置与爬虫保持一致
LOG_DIR = "log"
DATA_DIR = "data"
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

# 全局过滤黑名单（与爬虫skip_keywords统一并扩充）
GLOBAL_SKIP_WORDS = {
    '首页', '机构设置', '理论学习', '下载专区', '网站首页', '快速链接',
    '邮箱', '门户', '微博', '微信', 'English', '导航', '当前位置',
    '第一页', '上一页', '下一页', '尾页', '跳转到', '电话', '邮编', '地址',
    '版权所有', '苏ICP备', '党委宣传部', '新闻中心', '学校概况', '校长致辞',
    '学校简介', '现任领导', '组织机构', '校区地图', '校园风光', '知名校友',
    '院部设置', '师资概况', '教育教学', '科学研究', '招生就业', '合作交流',
    '公共服务', '校园文化', '苏大新闻', '媒体聚焦', '改革之窗', '综合新闻',
    '教学科研', '院部动态', '菁菁校园', '苏大影像', '苏大人物', '苏大史苑',
    '新媒体', '东吴大学', '通知公告', '公示', '附表', '文件下载', '填报模板'
}

# 日期正则匹配规则
DATE_PATTERNS = [
    r"(\d{4})[-年](\d{1,2})[-月](\d{1,2})",
    r"(\d{4})-(\d{2})-(\d{2})",
    r"(\d{4})/(\d{2})/(\d{2})"
]


class NewsDataCleaner:
    def __init__(self):
        self.raw_data = None
        self.clean_data = []
        self.clean_stats = {
            "raw_total": 0,
            "after_duplicate": 0,
            "after_filter": 0,
            "drop_url_dup": 0,
            "drop_title_dup": 0,
            "drop_invalid_title": 0,
            "drop_no_date": 0,
            "drop_black_word": 0,
            "university_distribute": Counter(),
            "category_distribute": Counter()
        }

    def load_json_file(self, file_path):
        """读取爬虫导出的原始JSON文件"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"数据文件不存在：{file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            self.raw_data = json.load(f)
        self.clean_stats["raw_total"] = self.raw_data.get("total_count", 0)
        print(f"✅ 加载原始数据完成，原始新闻总数：{self.clean_stats['raw_total']}")
        return self.raw_data

    def load_memory_news(self, news_list):
        """直接接收爬虫内存中的all_news列表，无需读取文件"""
        self.raw_data = {"news": news_list}
        self.clean_stats["raw_total"] = len(news_list)
        print(f"✅ 加载内存新闻数据，原始新闻总数：{self.clean_stats['raw_total']}")

    def standardize_date(self, date_str):
        """统一日期格式为 YYYY-MM-DD，无日期返回空"""
        if not date_str:
            return ""
        text = str(date_str).strip()
        for pat in DATE_PATTERNS:
            match = re.search(pat, text)
            if match:
                year, month, day = match.groups()
                try:
                    dt = datetime(int(year), int(month), int(day))
                    return dt.strftime("%Y-%m-%d")
                except ValueError:
                    continue
        return ""

    def clean_text(self, text):
        """文本清洗：去除特殊符号、多余换行空格、无效字符"""
        if not text:
            return ""
        # 移除不可见控制字符
        text = re.sub(r"[\x00-\x1F\x7F]", "", text)
        # 保留中英文、数字、基础标点，剔除广告/乱码符号
        text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9\s\.\,\!\?\-\:：\。\，\！\？\；\（\）\【\】]', "", text)
        # 压缩连续空白、换行
        text = re.sub(r"\s+", " ", text)
        return text.strip()

    def is_black_title(self, title):
        """标题包含黑名单关键词直接丢弃"""
        for word in GLOBAL_SKIP_WORDS:
            if word in title:
                return True
        return False

    def url_simplify(self, url):
        """简化URL用于去重：去除参数、锚点"""
        parse = urlparse(url)
        return f"{parse.scheme}://{parse.netloc}{parse.path}"

    def deduplicate(self, news_list):
        """两层去重：1.URL唯一去重 2.高度相似标题去重"""
        unique_url_set = set()
        unique_title_set = set()
        temp_list = []
        for news in news_list:
            raw_url = news.get("url", "")
            simple_url = self.url_simplify(raw_url)
            title = news.get("title", "")
            # URL完全重复
            if simple_url in unique_url_set:
                self.clean_stats["drop_url_dup"] += 1
                continue
            unique_url_set.add(simple_url)
            # 标题高度重复（去除标点后匹配）
            clean_title_key = re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9]", "", title)
            if len(clean_title_key) > 6 and clean_title_key in unique_title_set:
                self.clean_stats["drop_title_dup"] += 1
                continue
            unique_title_set.add(clean_title_key)
            temp_list.append(news)
        self.clean_stats["after_duplicate"] = len(temp_list)
        print(f"去重完成，URL重复丢弃{self.clean_stats['drop_url_dup']}条，标题重复丢弃{self.clean_stats['drop_title_dup']}条，剩余{len(temp_list)}条")
        return temp_list

    def filter_invalid_news(self, news_list):
        """过滤无效新闻：短标题、无日期、黑名单标题、空内容"""
        valid_list = []
        for news in news_list:
            title = news.get("title", "")
            publish_date = news.get("publish_date", "")
            content = news.get("content", "")

            # 黑名单标题过滤
            if self.is_black_title(title):
                self.clean_stats["drop_black_word"] += 1
                continue

            # 标题过短过滤
            clean_title = self.clean_text(title)
            if len(clean_title) < 6:
                self.clean_stats["drop_invalid_title"] += 1
                continue

            # 无有效发布日期过滤
            std_date = self.standardize_date(publish_date)
            if not std_date:
                self.clean_stats["drop_no_date"] += 1
                news["publish_date"] = ""
                continue
            news["publish_date"] = std_date

            # 清洗标题与正文
            news["title"] = clean_title
            news["content"] = self.clean_text(content)
            news["url"] = self.url_simplify(news["url"])

            valid_list.append(news)
            # 统计分布
            self.clean_stats["university_distribute"][news["university"]] += 1
            self.clean_stats["category_distribute"][news["category"]] += 1

        self.clean_stats["after_filter"] = len(valid_list)
        print(f"无效数据过滤完成：黑名单{self.clean_stats['drop_black_word']}、短标题{self.clean_stats['drop_invalid_title']}、无日期{self.clean_stats['drop_no_date']}，最终有效数据{len(valid_list)}条")
        return valid_list

    def full_clean_process(self):
        """完整清洗流水线：去重→标准化→过滤"""
        if self.raw_data is None:
            raise ValueError("请先加载原始数据（load_json_file / load_memory_news）")
        raw_news = self.raw_data.get("news", [])
        # 1.去重
        dedup_list = self.deduplicate(raw_news)
        # 2.清洗文本+标准化日期+过滤无效
        self.clean_data = self.filter_invalid_news(dedup_list)
        print("\n===== 数据清洗全流程完成 =====")
        return self.clean_data

    def save_clean_json(self, out_filename=None):
        """输出清洗后的完整JSON文件"""
        if not self.clean_data:
            print("无清洗后数据，跳过保存")
            return None
        if out_filename is None:
            time_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_filename = f"{DATA_DIR}/clean_news_{time_str}.json"

        output_data = {
            "clean_time": datetime.now().isoformat(),
            "clean_statistics": self.clean_stats,
            "university_count": dict(self.clean_stats["university_distribute"]),
            "category_count": dict(self.clean_stats["category_distribute"]),
            "valid_news_count": len(self.clean_data),
            "news": self.clean_data
        }
        with open(out_filename, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        print(f"✅ 清洗数据已保存至：{out_filename}")
        return out_filename

    def export_simple_txt(self, txt_path=None):
        """导出简易可读文本，方便快速查看"""
        if not self.clean_data:
            return None
        if txt_path is None:
            time_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            txt_path = f"{DATA_DIR}/clean_news_simple_{time_str}.txt"

        lines = ["【多高校清洗后新闻汇总】\n"]
        lines.append(f"原始总数：{self.clean_stats['raw_total']}  有效清洗后：{len(self.clean_data)}\n")
        lines.append("-" * 80 + "\n")
        for idx, item in enumerate(self.clean_data, 1):
            line = (
                f"{idx}.【{item['university']}】{item['publish_date']} | 分类：{item['category']}\n"
                f"标题：{item['title']}\n"
                f"链接：{item['url']}\n"
                f"关键词：{','.join(item['keywords'])}\n"
                f"摘要：{item['content'][:200]}...\n"
                + "-" * 80 + "\n"
            )
            lines.append(line)
        with open(txt_path, "w", encoding="utf-8") as f:
            f.writelines(lines)
        print(f"✅ 简易文本导出完成：{txt_path}")
        return txt_path

    def print_clean_summary(self):
        """控制台打印清洗统计汇总"""
        print("\n==================== 清洗统计报告 ====================")
        print(f"原始新闻总量：{self.clean_stats['raw_total']}")
        print(f"URL重复丢弃：{self.clean_stats['drop_url_dup']}")
        print(f"标题重复丢弃：{self.clean_stats['drop_title_dup']}")
        print(f"黑名单栏目丢弃：{self.clean_stats['drop_black_word']}")
        print(f"无效短标题丢弃：{self.clean_stats['drop_invalid_title']}")
        print(f"无发布日期丢弃：{self.clean_stats['drop_no_date']}")
        print(f"清洗后有效新闻：{self.clean_stats['after_filter']}")
        print("\n--- 各高校有效新闻分布 ---")
        for uni, cnt in self.clean_stats["university_distribute"].most_common():
            print(f"{uni}：{cnt} 条")
        print("\n--- 新闻分类分布 ---")
        for cat, cnt in self.clean_stats["category_distribute"].most_common():
            print(f"{cat}：{cnt} 条")
        print("======================================================")


# 对接爬虫直接调用示例
if __name__ == "__main__":
    from university_spider import UniversityNewsSpider

    print("===== 数据清洗模块两种使用方式演示 =====")
    mode = input("请选择模式：1=读取本地JSON文件清洗  2=实时爬取后直接清洗  输入数字：").strip()

    cleaner = NewsDataCleaner()

    if mode == "1":
        # 模式1：读取之前爬虫保存的json文件
        json_list = [f for f in os.listdir(DATA_DIR) if f.endswith(".json") and f.startswith("news_")]
        if not json_list:
            print("data目录无原始爬虫JSON文件，请先运行爬虫采集数据")
            exit()
        print("可清洗文件列表：")
        for i, fname in enumerate(json_list, 1):
            print(f"{i}. {fname}")
        sel = int(input("输入文件序号：")) - 1
        target_file = os.path.join(DATA_DIR, json_list[sel])
        cleaner.load_json_file(target_file)

    elif mode == "2":
        # 模式2：实时爬虫+内存直接清洗，不落地原始文件
        spider = UniversityNewsSpider()
        uni_list = ["江苏师范大学", "徐州医科大学"]
        news_data, _ = spider.crawl_multiple_universities(uni_list, pages=1, with_detail=True)
        cleaner.load_memory_news(news_data)
    else:
        print("输入错误，退出程序")
        exit()

    # 执行完整清洗流水线
    cleaner.full_clean_process()
    # 打印统计报告
    cleaner.print_clean_summary()
    # 保存清洗后JSON
    cleaner.save_clean_json()
    # 导出简易文本
    cleaner.export_simple_txt()
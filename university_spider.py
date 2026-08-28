"""
多高校新闻爬虫模块 - Selenium 兜底版
支持高校：江苏师范大学、苏州大学、徐州医科大学、南通大学

说明：
1. 主流程仍然优先使用 requests 获取静态 HTML 页面。
2. 如果 requests 请求失败，或者请求成功但没有解析出有效新闻，
   则自动尝试使用 Selenium 模拟浏览器动态获取页面源码。
3. Selenium 是兜底方案，不影响原有 requests 主流程。
"""

import requests
import time
import random
import re
import json
import logging
from lxml import html
from urllib.parse import urljoin
from datetime import datetime
from collections import Counter

# Selenium 兜底导入：如果没安装 selenium，程序不会直接崩溃
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    SELENIUM_AVAILABLE = True
except ImportError:
    webdriver = None
    Options = None
    SELENIUM_AVAILABLE = False

from config import (
    get_random_ua, BASE_HEADERS, REQUEST_TIMEOUT,
    DELAY_MIN, DELAY_MAX, MAX_RETRIES, RETRY_DELAY,
    PRESET_UNIVERSITIES, NEWS_CATEGORIES, LOG_DIR, DATA_DIR
)

# 配置日志
log_filename = f"{LOG_DIR}/university_spider_{datetime.now().strftime('%Y%m%d')}.log"

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 清除已有处理器
logger.handlers.clear()

file_handler = logging.FileHandler(log_filename, encoding='utf-8')
console_handler = logging.StreamHandler()

formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)


class UniversityNewsSpider:
    """多高校新闻爬虫类 - 支持4所高校"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(BASE_HEADERS)

        # 预设高校库
        self.preset_universities = PRESET_UNIVERSITIES

        # 用户自定义高校
        self.custom_universities = {}

        # 统计信息
        self.stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'start_time': None,
            'end_time': None,
            'universities': {}
        }

        # 所有爬取的新闻
        self.all_news = []

        # 需要跳过的关键词，防止把导航栏、页脚、栏目名当成新闻
        self.skip_keywords = [
            '首页', '机构设置', '理论学习', '下载专区', '网站首页', '快速链接',
            '邮箱', '门户', '微博', '微信', 'English', '导航', '当前位置',
            '第一页', '上一页', '下一页', '尾页', '跳转到', '电话', '邮编', '地址',
            '版权所有', '苏ICP备', '党委宣传部', '新闻中心', '学校概况', '校长致辞',
            '学校简介', '现任领导', '组织机构', '校区地图', '校园风光', '知名校友',
            '院部设置', '师资概况', '教育教学', '科学研究', '招生就业', '合作交流',
            '公共服务', '校园文化', '苏大新闻', '媒体聚焦', '改革之窗', '综合新闻',
            '教学科研', '院部动态', '菁菁校园', '苏大影像', '苏大人物', '苏大史苑',
            '新媒体', '东吴大学'
        ]

        logger.info("=" * 60)
        logger.info("多高校新闻爬虫初始化完成（Selenium 兜底版）")
        logger.info(f"预配置高校数: {len(self.preset_universities)}")
        logger.info(f"Selenium 是否可用: {'是' if SELENIUM_AVAILABLE else '否'}")
        logger.info("=" * 60)

    def _get_headers(self, university_name=None):
        """获取随机 UA 的请求头"""
        headers = {
            'User-Agent': get_random_ua(),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        return headers

    def _random_delay(self):
        """随机延时，避免连续高频访问目标网站"""
        delay = random.uniform(DELAY_MIN, DELAY_MAX)
        time.sleep(delay)

    def fetch_page(self, url, university_name=None, retry=0):
        """
        使用 requests 请求页面。
        这是主请求方式，速度快，适合普通静态 HTML 页面。
        """
        try:
            logger.info(f"requests 请求: {url}")

            response = self.session.get(
                url,
                headers=self._get_headers(university_name),
                timeout=REQUEST_TIMEOUT,
                allow_redirects=True
            )

            if response.status_code == 200:
                # 南通大学和苏州大学特殊编码处理
                if university_name in ['南通大学', '苏州大学']:
                    try:
                        content = response.content.decode('utf-8', errors='ignore')
                        logger.info(f"requests 请求成功: {url} (使用 UTF-8 编码，忽略错误)")
                        return content
                    except Exception:
                        content = response.text
                        logger.info(f"requests 请求成功: {url}")
                        return content
                else:
                    response.encoding = response.apparent_encoding or 'utf-8'
                    logger.info(f"requests 请求成功: {url}")
                    return response.text
            else:
                logger.warning(f"状态码异常: {response.status_code}")

        except requests.exceptions.Timeout:
            logger.error(f"requests 请求超时: {url}")
        except requests.exceptions.ConnectionError:
            logger.error(f"requests 连接错误: {url}")
        except Exception as e:
            logger.error(f"requests 请求异常: {url} - {str(e)}")

        # requests 请求失败后重试
        if retry < MAX_RETRIES:
            logger.info(f"第 {retry + 1} 次重试 requests 请求...")
            time.sleep(RETRY_DELAY)
            return self.fetch_page(url, university_name, retry + 1)

        return None

    def fetch_page_by_selenium(self, url, wait_seconds=3):
        """
        使用 Selenium 动态获取页面源码。
        这是兜底方案：
        1. requests 请求失败时使用；
        2. requests 请求成功但 XPath 没有解析出有效新闻时使用。
        """
        if not SELENIUM_AVAILABLE:
            logger.warning("未安装 selenium，跳过 Selenium 动态抓取")
            return None

        driver = None

        try:
            logger.info(f"Selenium 动态请求: {url}")

            chrome_options = Options()
            chrome_options.add_argument("--headless")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--window-size=1920,1080")

            # Selenium 4 通常可以自动管理 ChromeDriver
            driver = webdriver.Chrome(options=chrome_options)

            driver.get(url)
            time.sleep(wait_seconds)

            page_source = driver.page_source
            logger.info(f"Selenium 请求成功: {url}")

            return page_source

        except Exception as e:
            logger.error(f"Selenium 请求失败: {url} - {str(e)}")
            return None

        finally:
            if driver:
                driver.quit()

    def extract_keywords(self, text):
        """从标题和正文中提取关键词"""
        if not text:
            return []

        stop_words = {
            '的', '了', '和', '与', '在', '是', '被', '把', '也', '都', '还', '就',
            '有', '这', '那', '你', '我', '他', '她', '它', '们', '但', '而', '却',
            '又', '并', '且', '或', '如', '等', '便', '只', '可', '会', '能'
        }

        words = re.findall(r'[\u4e00-\u9fa5]{2,4}', text)
        words = [w for w in words if w not in stop_words and len(w) >= 2]

        word_counts = Counter(words)

        return [w for w, c in word_counts.most_common(8)]

    def classify_news(self, title, content):
        """
        对新闻进行关键词规则分类。
        不是词云，是根据标题和正文命中的关键词来判断新闻类别。
        """
        text = (title + ' ' + content).lower()

        category_scores = {}

        for category, keywords in NEWS_CATEGORIES.items():
            score = sum(1 for kw in keywords if kw.lower() in text)
            if score > 0:
                category_scores[category] = score

        if category_scores:
            return max(category_scores, key=category_scores.get)

        return '其他'

    def _is_valid_news_title(self, title):
        """验证标题是否为有效新闻标题，过滤导航栏、栏目名、无效短文本"""
        if not title or len(title) < 5:
            return False

        if any(kw in title for kw in self.skip_keywords):
            return False

        if len(title) < 8 and not any(c in title for c in ['！', '？', '…', '：', '，', '。']):
            return False

        has_date = bool(re.search(r'\d{4}[-年]', title))

        has_event = any(kw in title for kw in [
            '举办', '举行', '召开', '开展', '启动', '发布',
            '获批', '获奖', '来访', '合作', '签约', '揭牌', '成立', '捐赠',
            '毕业', '招生', '就业', '招聘', '考试', '竞赛', '讲座',
            '论坛', '会议', '活动', '比赛', '演出'
        ])

        if len(title) < 12 and not has_date and not has_event:
            return False

        return True

    def _clean_text(self, text):
        """清理正文中的乱码和特殊字符"""
        if not text:
            return ""

        text = re.sub(
            r'[^\u4e00-\u9fa5a-zA-Z0-9\s\.\,\!\?\-\:：\。\，\！\？\；\（\）\【\】]',
            '',
            text
        )
        return text.strip()

    def _parse_suda_news(self, tree):
        """苏州大学专用解析规则"""
        items = tree.xpath("//tr[td[contains(text(), '-') or td[span[contains(text(), '-')]]]]")

        if items:
            logger.info(f"苏州大学使用 table 行选择器，找到 {len(items)} 项")
            return items

        items = tree.xpath("//li[span[contains(@class, 'date') or contains(@class, 'time')]]")
        if items:
            return items

        return tree.xpath("//li[a[@href]]")

    def _parse_generic_news(self, tree):
        """通用新闻列表解析规则"""
        news_items = tree.xpath("//ul[contains(@class, 'news_list')]/li")

        if not news_items:
            news_items = tree.xpath("//li[span[contains(@class, 'date') or contains(@class, 'time')]]")

        if not news_items:
            all_li = tree.xpath("//li")
            news_items = []

            for li in all_li:
                li_text = html.tostring(li, encoding='unicode')

                if re.search(r'\d{4}-\d{2}-\d{2}', li_text):
                    if li.xpath(".//a"):
                        news_items.append(li)

        return news_items

    def parse_news_list(self, html_content, university_info):
        """解析静态新闻列表页，提取标题、链接、发布时间等字段"""
        if not html_content:
            return []

        news_list = []
        university_name = university_info['name']

        try:
            tree = html.fromstring(html_content)

            # 根据不同高校使用不同解析策略
            if university_name == '苏州大学':
                news_items = self._parse_suda_news(tree)
            else:
                news_items = self._parse_generic_news(tree)

            logger.info(f"找到 {len(news_items)} 个候选条目")

            for item in news_items:
                try:
                    a_tag = item.xpath(".//a")
                    if not a_tag:
                        continue

                    a = a_tag[0]

                    title = a.xpath("string()").strip()
                    link = a.get('href', '').strip()

                    if not self._is_valid_news_title(title):
                        continue

                    if link and not link.startswith('http'):
                        link = urljoin(university_info['base_url'], link)

                    # 提取日期
                    publish_date = ""

                    date_span = item.xpath(
                        ".//span[contains(@class, 'date') or contains(@class, 'time')]/text()"
                    )

                    if date_span:
                        publish_date = date_span[0].strip()

                    if not publish_date:
                        item_text = html.tostring(item, encoding='unicode')
                        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', item_text)

                        if date_match:
                            publish_date = date_match.group(1)

                    news_list.append({
                        'title': title,
                        'url': link,
                        'publish_date': publish_date,
                        'university': university_info['name'],
                        'university_type': university_info.get('type', '未知'),
                        'university_location': university_info.get('location', '未知'),
                        'content': '',
                        'category': '',
                        'keywords': []
                    })

                except Exception as e:
                    logger.error(f"解析单个新闻条目失败: {str(e)}")
                    continue

        except Exception as e:
            logger.error(f"解析 HTML 失败: {str(e)}")

        logger.info(f"有效新闻条目: {len(news_list)} 条")

        return news_list

    def parse_news_detail(self, url, university_name=None):
        """解析静态新闻详情页，提取正文摘要"""
        if not url:
            return ""

        # 苏州大学微信公众号链接无法直接获取正文
        if university_name == '苏州大学':
            return "（微信公众号文章，请点击链接查看原文）"

        html_content = self.fetch_page(url, university_name=university_name)

        # 详情页 requests 失败时，也可以用 Selenium 兜底
        if not html_content:
            logger.info("详情页 requests 获取失败，尝试 Selenium 动态获取")
            html_content = self.fetch_page_by_selenium(url)

        if not html_content:
            return ""

        try:
            tree = html.fromstring(html_content)

            content_parts = []

            content_patterns = [
                "//div[contains(@class, 'content')]//text()",
                "//div[contains(@class, 'article')]//text()",
                "//div[contains(@class, 'news-content')]//text()",
                "//div[@class='v_news_content']//text()",
                "//article//text()",
                "//div[@id='content']//text()",
                "//div[@class='TRS_Editor']//text()",
                "//p//text()",
            ]

            for pattern in content_patterns:
                elems = tree.xpath(pattern)

                if elems:
                    for elem in elems:
                        text = elem.strip()

                        if text and len(text) > 10:
                            cleaned = self._clean_text(text)

                            if cleaned and len(cleaned) > 10:
                                content_parts.append(cleaned)

                    if content_parts:
                        break

            content = ' '.join(content_parts)
            content = re.sub(r'\s+', ' ', content).strip()

            if len(content) > 500:
                content = content[:500] + "..."

            return content if content else ""

        except Exception as e:
            logger.error(f"解析详情页失败 {url}: {str(e)}")
            return ""

    def crawl_by_university_name(self, university_name, pages=2, with_detail=False):
        """根据高校名称爬取新闻"""
        if university_name in self.preset_universities:
            university_info = self.preset_universities[university_name].copy()
        elif university_name in self.custom_universities:
            university_info = self.custom_universities[university_name].copy()
        else:
            logger.error(f"未找到高校配置: {university_name}")
            return [], {'error': f'未找到高校 "{university_name}" 的配置', 'total': 0}

        logger.info("=" * 60)
        logger.info(f"开始爬取: {university_info['name']}")
        logger.info(f"类型: {university_info.get('type', '未知')}")
        logger.info(f"地点: {university_info.get('location', '未知')}")
        logger.info(f"URL: {university_info['news_url']}")
        logger.info(f"爬取页数: {pages}")
        logger.info(f"获取详情: {with_detail}")
        logger.info("=" * 60)

        university_news = []

        for page in range(1, pages + 1):

            if page == 1:
                page_url = university_info['news_url']
            else:
                if '.htm' in university_info['news_url']:
                    page_url = university_info['news_url'].replace('.htm', f'_{page}.htm')
                elif '.psp' in university_info['news_url']:
                    base = university_info['news_url'].replace('.psp', '')
                    page_url = f"{base}_{page}.psp"
                else:
                    page_url = f"{university_info['news_url']}?page={page}"

            # 第一步：优先使用 requests 获取页面
            html_content = self.fetch_page(page_url, university_name=university_name)

            # 第二步：如果 requests 获取失败，则使用 Selenium 兜底
            if not html_content:
                logger.info("requests 获取失败，尝试使用 Selenium 动态获取")
                html_content = self.fetch_page_by_selenium(page_url)

            if not html_content:
                logger.warning(f"页面获取失败，跳过: {page_url}")
                continue

            # 第三步：解析新闻列表
            news_list = self.parse_news_list(html_content, university_info)

            # 第四步：如果 requests 页面解析不到新闻，则使用 Selenium 再试一次
            if not news_list:
                logger.info("requests 页面未解析出有效新闻，尝试使用 Selenium 动态获取")
                selenium_html = self.fetch_page_by_selenium(page_url)

                if selenium_html:
                    selenium_news_list = self.parse_news_list(selenium_html, university_info)

                    if selenium_news_list:
                        news_list = selenium_news_list
                        logger.info(f"Selenium 兜底成功，解析到 {len(news_list)} 条新闻")
                    else:
                        logger.warning("Selenium 页面仍未解析出有效新闻")

            logger.info(f"第 {page} 页解析到 {len(news_list)} 条有效新闻")

            for news in news_list:
                try:
                    if with_detail:
                        news['content'] = self.parse_news_detail(news['url'], university_name)

                    news['category'] = self.classify_news(news['title'], news['content'])
                    news['keywords'] = self.extract_keywords(news['title'] + ' ' + news['content'])

                    university_news.append(news)

                except Exception as e:
                    logger.error(f"处理新闻失败: {str(e)}")

                self._random_delay()

            self._random_delay()

        logger.info(f"爬取完成: {len(university_news)} 条有效新闻")

        return university_news, {
            'university': university_info['name'],
            'count': len(university_news),
            'pages': pages
        }

    def crawl_multiple_universities(self, university_names, pages=2, with_detail=False):
        """爬取多个高校的新闻"""
        self.stats = {
            'total': 0,
            'success': 0,
            'failed': 0,
            'start_time': datetime.now(),
            'end_time': None,
            'universities': {},
            'errors': []
        }

        self.all_news = []

        logger.info("=" * 60)
        logger.info("开始多高校爬取任务")
        logger.info(f"目标高校: {university_names}")
        logger.info(f"每校爬取页数: {pages}")
        logger.info("=" * 60)

        for uni_name in university_names:
            try:
                news, uni_stats = self.crawl_by_university_name(
                    uni_name,
                    pages,
                    with_detail
                )

                if news:
                    self.all_news.extend(news)
                    self.stats['success'] += len(news)
                    self.stats['universities'][uni_name] = {
                        'count': len(news),
                        'status': 'success'
                    }
                else:
                    self.stats['failed'] += 1
                    self.stats['universities'][uni_name] = {
                        'count': 0,
                        'status': 'failed'
                    }
                    self.stats['errors'].append(f"爬取 {uni_name} 失败")

            except Exception as e:
                logger.error(f"爬取 {uni_name} 异常: {str(e)}")
                self.stats['failed'] += 1
                self.stats['errors'].append(str(e))

        self.stats['total'] = len(self.all_news)
        self.stats['end_time'] = datetime.now()

        elapsed = (self.stats['end_time'] - self.stats['start_time']).total_seconds()

        success_university_count = len([
            u for u in self.stats['universities'].values()
            if u.get('status') == 'success'
        ])

        logger.info("\n" + "=" * 60)
        logger.info("多高校爬取任务完成")
        logger.info(f"总计爬取: {self.stats['total']} 条有效新闻")
        logger.info(f"成功高校数: {success_university_count}")
        logger.info(f"耗时: {elapsed:.2f} 秒")
        logger.info("=" * 60)

        return self.all_news, self.stats

    def search_news(self, keyword):
        """在已爬取的新闻中搜索关键词"""
        if not keyword:
            return self.all_news

        keyword_lower = keyword.lower()
        results = []

        for news in self.all_news:
            if (
                keyword_lower in news['title'].lower()
                or keyword_lower in news['content'].lower()
                or any(keyword_lower in kw for kw in news.get('keywords', []))
            ):
                results.append(news)

        return results

    def filter_by_category(self, category):
        """按分类筛选"""
        return [n for n in self.all_news if n.get('category') == category]

    def get_statistics(self):
        """获取统计信息"""
        stats = {
            'total_count': len(self.all_news),
            'by_university': {},
            'by_category': {},
            'by_type': {}
        }

        for news in self.all_news:
            uni = news.get('university', '未知')
            stats['by_university'][uni] = stats['by_university'].get(uni, 0) + 1

            cat = news.get('category', '其他')
            stats['by_category'][cat] = stats['by_category'].get(cat, 0) + 1

            typ = news.get('university_type', '未知')
            stats['by_type'][typ] = stats['by_type'].get(typ, 0) + 1

        return stats

    def get_all_keywords(self, top_n=30):
        """获取所有新闻中的高频关键词"""
        all_keywords = []

        for news in self.all_news:
            all_keywords.extend(news.get('keywords', []))

        return Counter(all_keywords).most_common(top_n)

    def save_to_json(self, filename=None):
        """保存数据到 JSON 文件"""
        if filename is None:
            filename = f"{DATA_DIR}/news_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        data = {
            'crawl_time': datetime.now().isoformat(),
            'total_count': len(self.all_news),
            'statistics': self.get_statistics(),
            'news': self.all_news
        }

        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(f"数据已保存到: {filename}")

        return filename

    def get_available_universities(self):
        """获取所有可用高校列表"""
        return list(self.preset_universities.keys())

    def add_custom_university(self, name, base_url, news_url, uni_type='未知', location='未知'):
        """添加自定义高校"""
        self.custom_universities[name] = {
            'name': name,
            'base_url': base_url,
            'news_url': news_url,
            'type': uni_type,
            'location': location
        }

        logger.info(f"已添加自定义高校: {name}")


# ==================== 交互式测试代码 ====================
if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("多高校新闻爬虫系统 - Selenium 兜底版")
    print("支持高校：江苏师范大学、苏州大学、徐州医科大学、南通大学")
    print("=" * 70 + "\n")

    spider = UniversityNewsSpider()

    print("📚 预配置高校列表:")
    available_unis = spider.get_available_universities()

    for i, uni in enumerate(available_unis, 1):
        print(f"  {i}. {uni}")

    print("\n" + "-" * 50)

    print("\n【请输入要爬取的高校】")
    print("提示：")
    print("  - 只能输入上面列表中的高校名称")
    print("  - 多个高校请用英文逗号分隔，如: 江苏师范大学,苏州大学")
    print("  - 支持中英文逗号，程序会自动识别")
    print("  - 直接回车将使用默认: 江苏师范大学")

    user_input = input("\n请输入高校名称: ").strip()

    if not user_input:
        user_input = "江苏师范大学"
        print(f"使用默认: {user_input}")

    user_input = user_input.replace('，', ',')
    university_names = [name.strip() for name in user_input.split(',') if name.strip()]

    valid_names = []
    invalid_names = []

    for name in university_names:
        if name in spider.get_available_universities():
            valid_names.append(name)
        else:
            invalid_names.append(name)

    if invalid_names:
        print(f"\n⚠️ 以下高校不在支持列表中，已忽略: {invalid_names}")

    if not valid_names:
        print("\n❌ 没有有效的高校名称，请重新运行并输入正确的高校名称")
        print(f"支持的高校: {spider.get_available_universities()}")
        exit()

    print(f"\n✅ 将爬取 {len(valid_names)} 所高校: {valid_names}")

    pages_input = input("\n请输入每校爬取页数 (1-5，默认1页): ").strip()
    pages = int(pages_input) if pages_input.isdigit() and 1 <= int(pages_input) <= 5 else 1

    print(f"✅ 每校爬取 {pages} 页")

    detail_input = input("\n是否获取新闻详情内容？(y/n，默认n): ").strip().lower()
    with_detail = detail_input == 'y'

    print(f"✅ 获取详情: {'是' if with_detail else '否'}")

    print("\n" + "-" * 50)
    print("🚀 开始爬取新闻...\n")

    all_news, stats = spider.crawl_multiple_universities(
        university_names=valid_names,
        pages=pages,
        with_detail=with_detail
    )

    print("\n" + "=" * 50)
    print("📊 爬取结果汇总")
    print("=" * 50)
    print(f"  📰 总新闻数: {len(all_news)}")

    success_count = len([
        u for u in stats['universities'].values()
        if u.get('status') == 'success'
    ])

    print(f"  ✅ 成功高校: {success_count}")
    print(f"  ❌ 失败高校: {stats['failed']}")

    if stats.get('errors'):
        print(f"  ⚠️ 错误信息: {stats['errors']}")

    if all_news:
        print("\n📋 新闻列表（前10条）:")
        print("-" * 60)

        for i, n in enumerate(all_news[:10], 1):
            print(f"{i:2d}. [{n['university']}] {n['title'][:50]}")
            print(f"     日期: {n['publish_date']} | 分类: {n.get('category', '未分类')}")

            if n.get('keywords'):
                print(f"     关键词: {', '.join(n['keywords'][:4])}")

            print()

        print("\n📈 统计信息:")
        stats_data = spider.get_statistics()

        if stats_data['by_university']:
            print("  按高校统计:")

            for uni, count in stats_data['by_university'].items():
                print(f"    - {uni}: {count} 条")

        if stats_data['by_category']:
            print("  按分类统计:")

            for cat, count in stats_data['by_category'].items():
                print(f"    - {cat}: {count} 条")

        keywords = spider.get_all_keywords(10)

        if keywords:
            print("\n🏷️ 高频关键词 TOP10:")

            for kw, count in keywords:
                print(f"    {kw}: {count} 次")

        save_input = input("\n💾 是否保存数据到 JSON 文件？(y/n，默认y): ").strip().lower()

        if save_input != 'n':
            filename = spider.save_to_json()
            print(f"✅ 数据已保存到: {filename}")

    else:
        print("\n❌ 没有爬取到任何新闻，请检查网络或高校配置")

    print("\n" + "=" * 70)
    print("测试完成")
    print("=" * 70)
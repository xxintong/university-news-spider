"""
配置文件 - 爬虫模块专用配置
支持多高校动态查询
"""

import random
import os

# ==================== 请求头配置 ====================
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
]

def get_random_ua():
    """随机获取User-Agent"""
    return random.choice(USER_AGENTS)

# 基础请求头
BASE_HEADERS = {
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Accept-Encoding': 'gzip, deflate, br',
    'Connection': 'keep-alive',
}

# ==================== 爬取参数 ====================
REQUEST_TIMEOUT = 15
DELAY_MIN = 1.0
DELAY_MAX = 3.0
MAX_RETRIES = 3
RETRY_DELAY = 2

# ==================== 预配置高校库（保留4所）====================
PRESET_UNIVERSITIES = {
    '江苏师范大学': {
        'name': '江苏师范大学',
        'base_url': 'http://xcb.jsnu.edu.cn',
        'news_url': 'http://xcb.jsnu.edu.cn/8402/list11.htm',
        'type': '师范类',
        'location': '徐州',
        'status': '可用'
    },
    '苏州大学': {
        'name': '苏州大学',
        'base_url': 'https://www.suda.edu.cn',
        'news_url': 'https://www.suda.edu.cn/suda_news/xmt/index.html',
        'type': '综合类',
        'location': '苏州',
        'status': '可用'
    },
    '徐州医科大学': {
        'name': '徐州医科大学',
        'base_url': 'https://xcb.xzhmu.edu.cn',
        'news_url': 'https://xcb.xzhmu.edu.cn/index/mtyd/56.htm',
        'type': '医药类',
        'location': '徐州',
        'status': '可用'
    },
    '南通大学': {
        'name': '南通大学',
        'base_url': 'https://xcb.ntu.edu.cn',
        'news_url': 'https://xcb.ntu.edu.cn/3457/list11.psp',
        'type': '综合类',
        'location': '南通',
        'status': '可用'
    }
}

# 新闻分类关键词
NEWS_CATEGORIES = {
    '学术科研': ['科研', '学术', '论文', '项目', '基金', '实验室', '研究', '成果', '专利', '发表', '创新'],
    '人才培养': ['教学', '课程', '专业', '培养', '学生', '考试', '竞赛', '实习', '毕业', '就业', '招生'],
    '校园生活': ['活动', '文化', '艺术', '体育', '社团', '节日', '比赛', '演出', '讲座', '沙龙', '运动会'],
    '交流合作': ['合作', '交流', '访问', '签约', '协议', '共建', '联合', '国际', '海外', '来访', '校企'],
    '党建思政': ['党建', '思政', '党委', '书记', '党员', '学习', '精神', '会议', '组织', '教育'],
    '荣誉获奖': ['获奖', '荣誉', '表彰', '优秀', '先进', '称号', '入选', '获批', '成功', '突破'],
    '招生就业': ['招生', '就业', '招聘', '录取', '报考', '考研', '求职', '企业', '岗位', '供需洽谈'],
    '校友动态': ['校友', '毕业', '返校', '聚会', '捐赠', '杰出', '校友会', '校庆']
}

# ==================== 日志配置 ====================
LOG_DIR = 'log'
os.makedirs(LOG_DIR, exist_ok=True)

# 数据保存目录
DATA_DIR = 'data'
os.makedirs(DATA_DIR, exist_ok=True)
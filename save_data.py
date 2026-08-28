"""
数据持久化存储模块 save_data.py
1. 清洗后数据导出 CSV / Excel 至 dataset 目录
2. MySQL 建表、批量插入新闻数据，字段适配高校新闻业务
3. 存储过程日志统计、异常捕获记录
依赖：pandas、openpyxl、pymysql
pip install pandas openpyxl pymysql
"""
import os
import time
import logging
import pandas as pd
import pymysql
from datetime import datetime
from config import DATA_DIR, LOG_DIR

# 创建存储目录
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

# 日志配置
log_file = os.path.join(LOG_DIR, f"save_data_{datetime.now().strftime('%Y%m%d')}.log")
logger = logging.getLogger("save_data")
logger.setLevel(logging.INFO)
logger.handlers.clear()
file_handler = logging.FileHandler(log_file, encoding="utf-8")
console_handler = logging.StreamHandler()
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)
logger.addHandler(file_handler)
logger.addHandler(console_handler)

# ===================== MySQL 数据库配置（自行修改账号密码） =====================
MYSQL_CONFIG = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "你的sql密码",
    "database": "university_news_db",
    "charset": "utf8mb4"
}

# 新闻数据表建表语句
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS university_news (
    id INT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    university VARCHAR(64) NOT NULL COMMENT '高校名称',
    university_type VARCHAR(32) COMMENT '院校类型',
    university_location VARCHAR(32) COMMENT '院校所在地',
    title VARCHAR(512) NOT NULL COMMENT '新闻标题',
    news_url VARCHAR(1024) UNIQUE NOT NULL COMMENT '新闻唯一链接',
    publish_date DATE COMMENT '发布日期',
    category VARCHAR(32) COMMENT '新闻分类',
    content TEXT COMMENT '新闻摘要正文',
    keywords VARCHAR(512) COMMENT '关键词，逗号分隔',
    crawl_time DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT '爬取入库时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='多高校新闻业务数据表';
"""

# 批量插入SQL模板
INSERT_SQL = """
INSERT IGNORE INTO university_news 
(university, university_type, university_location, title, news_url, publish_date, category, content, keywords)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


class DataSaver:
    def __init__(self):
        self.save_stat = {
            "csv_save_count": 0,
            "excel_save_count": 0,
            "mysql_insert_count": 0,
            "mysql_duplicate_count": 0,
            "start_time": datetime.now()
        }

    def save_to_csv(self, clean_news_list, filename=None):
        """
        清洗后数据保存为CSV，存储至dataset文件夹
        :param clean_news_list: data_clean输出的清洗完成新闻列表
        :param filename: 自定义文件名，默认自动时间戳命名
        :return: 保存文件完整路径
        """
        if not clean_news_list:
            logger.warning("无有效清洗数据，CSV保存跳过")
            return None
        if filename is None:
            filename = f"news_clean_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        save_path = os.path.join(DATA_DIR, filename)
        # 转换DataFrame兼容pandas
        df = pd.DataFrame(clean_news_list)
        # keywords列表转字符串
        df["keywords"] = df["keywords"].apply(lambda x: ",".join(x))
        df.to_csv(save_path, index=False, encoding="utf-8-sig")
        self.save_stat["csv_save_count"] = len(clean_news_list)
        logger.info(f"CSV文件保存成功，路径：{save_path}，共{len(clean_news_list)}条数据")
        return save_path

    def save_to_excel(self, clean_news_list, filename=None):
        """
        清洗后数据导出Excel文件
        """
        if not clean_news_list:
            logger.warning("无有效清洗数据，Excel保存跳过")
            return None
        if filename is None:
            filename = f"news_clean_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        save_path = os.path.join(DATA_DIR, filename)
        df = pd.DataFrame(clean_news_list)
        df["keywords"] = df["keywords"].apply(lambda x: ",".join(x))
        with pd.ExcelWriter(save_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="高校新闻", index=False)
        self.save_stat["excel_save_count"] = len(clean_news_list)
        logger.info(f"Excel文件保存成功，路径：{save_path}，共{len(clean_news_list)}条数据")
        return save_path

    def init_mysql_table(self):
        """初始化数据库，不存在则创建库、新建新闻数据表"""
        try:
            # 先连接mysql服务创建数据库
            conn = pymysql.connect(
                host=MYSQL_CONFIG["host"],
                port=MYSQL_CONFIG["port"],
                user=MYSQL_CONFIG["user"],
                password=MYSQL_CONFIG["password"],
                charset=MYSQL_CONFIG["charset"]
            )
            cursor = conn.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_CONFIG['database']} DEFAULT CHARACTER SET utf8mb4;")
            conn.commit()
            cursor.close()
            conn.close()
            # 切换到业务库建表
            db_conn = pymysql.connect(**MYSQL_CONFIG)
            db_cursor = db_conn.cursor()
            db_cursor.execute(CREATE_TABLE_SQL)
            db_conn.commit()
            db_cursor.close()
            db_conn.close()
            logger.info("MySQL数据库、业务数据表初始化完成")
            return True
        except Exception as e:
            logger.error(f"MySQL初始化失败：{str(e)}")
            return False

    def batch_insert_mysql(self, clean_news_list):
        """批量插入清洗后新闻到MySQL，IGNORE自动跳过URL重复数据"""
        if not clean_news_list:
            logger.warning("无有效清洗数据，MySQL入库跳过")
            return 0
        # 初始化数据表
        if not self.init_mysql_table():
            return 0
        insert_data = []
        for news in clean_news_list:
            item_tuple = (
                news["university"],
                news["university_type"],
                news["university_location"],
                news["title"],
                news["url"],
                news["publish_date"],
                news["category"],
                news["content"],
                ",".join(news["keywords"])
            )
            insert_data.append(item_tuple)
        # 批量执行插入
        try:
            conn = pymysql.connect(**MYSQL_CONFIG)
            cursor = conn.cursor()
            affected_rows = cursor.executemany(INSERT_SQL, insert_data)
            conn.commit()
            # 计算重复数据：总条数 - 实际新增行数
            duplicate_num = len(insert_data) - affected_rows
            self.save_stat["mysql_insert_count"] = affected_rows
            self.save_stat["mysql_duplicate_count"] = duplicate_num
            logger.info(f"MySQL批量入库完成，新增{affected_rows}条，URL重复跳过{duplicate_num}条")
            cursor.close()
            conn.close()
            return affected_rows
        except Exception as e:
            logger.error(f"MySQL批量插入异常：{str(e)}")
            return 0

    def print_save_summary(self):
        """输出存储完整统计日志，对应需求：运行时间、成功条数、异常统计"""
        cost_seconds = (datetime.now() - self.save_stat["start_time"]).total_seconds()
        logger.info("\n==================== 数据存储统计汇总 ====================")
        logger.info(f"存储总耗时：{cost_seconds:.2f} 秒")
        logger.info(f"本地CSV保存条数：{self.save_stat['csv_save_count']}")
        logger.info(f"本地Excel保存条数：{self.save_stat['excel_save_count']}")
        logger.info(f"MySQL新增入库条数：{self.save_stat['mysql_insert_count']}")
        logger.info(f"MySQL重复跳过条数：{self.save_stat['mysql_duplicate_count']}")
        logger.info("==========================================================\n")
        print("\n===== 存储任务完成统计 =====")
        print(f"CSV/Excel存储：{self.save_stat['csv_save_count']} 条")
        print(f"MySQL新增数据：{self.save_stat['mysql_insert_count']} 条，重复过滤{self.save_stat['mysql_duplicate_count']}条")
        print(f"总耗时：{cost_seconds:.2f}s")


# ===================== 测试入口：对接data_clean清洗结果 =====================
if __name__ == "__main__":
    from data_clean import NewsDataCleaner
    from university_spider import UniversityNewsSpider

    # 1. 模拟完整流水线：爬虫采集 -> 数据清洗 -> 持久化存储
    spider = UniversityNewsSpider()
    raw_news, _ = spider.crawl_multiple_universities(["江苏师范大学"], pages=1, with_detail=True)

    # 2. 执行数据清洗
    cleaner = NewsDataCleaner()
    cleaner.load_memory_news(raw_news)
    clean_data = cleaner.full_clean_process()

    # 3. 初始化存储工具，执行全部存储逻辑
    saver = DataSaver()
    # 保存本地CSV
    saver.save_to_csv(clean_data)
    # 保存本地Excel
    saver.save_to_excel(clean_data)
    # MySQL批量入库
    saver.batch_insert_mysql(clean_data)
    # 打印统计日志
    saver.print_save_summary()

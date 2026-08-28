import os
from flask import Flask, render_template, request, jsonify, send_file
from university_spider import UniversityNewsSpider
from data_clean import NewsDataCleaner
from save_data import DataSaver
from config import PRESET_UNIVERSITIES

app = Flask(__name__)


@app.route('/')
def index():
    # 渲染前端页面，并把配置好的高校列表传给前端
    universities = list(PRESET_UNIVERSITIES.keys())
    return render_template('index.html', universities=universities)


@app.route('/api/crawl', methods=['POST'])
def start_crawl():
    """接收前端启动命令，执行全流程"""
    data = request.json
    selected_unis = data.get('universities', [])
    pages = int(data.get('pages', 1))
    keyword = data.get('keyword', '').strip()

    # 1. 基础校验 (前端已拦截，后端二次校验保障安全)
    if not selected_unis:
        return jsonify({'code': 400, 'msg': '请至少选择一所高校！'})
    if pages < 1 or pages > 10:
        return jsonify({'code': 400, 'msg': '爬取页数必须在1-10之间！'})

    try:
        # ================== 1. 启动爬虫 ==================
        spider = UniversityNewsSpider()
        raw_news, spider_stats = spider.crawl_multiple_universities(selected_unis, pages=pages, with_detail=True)

        # 关键词过滤（如果在前端输入了关键词）
        if keyword:
            raw_news = [news for news in raw_news if keyword in news['title'] or keyword in news.get('content', '')]

        total_crawled = len(raw_news)

        if total_crawled == 0:
            return jsonify({'code': 200, 'msg': '未爬取到有效数据',
                            'stats': {'total': 0, 'valid': 0, 'rate': '0%', 'exception': 0}, 'data': []})

        # ================== 2. 数据清洗 ==================
        cleaner = NewsDataCleaner()
        cleaner.load_memory_news(raw_news)
        clean_data = cleaner.full_clean_process()

        valid_count = len(clean_data)
        exception_count = total_crawled - valid_count
        success_rate = f"{(valid_count / total_crawled * 100):.1f}%" if total_crawled > 0 else "0%"

        # ================== 3. 持久化存储 (CSV & MySQL) ==================
        saver = DataSaver()
        csv_path = saver.save_to_csv(clean_data)  # 生成CSV用于一键导出
        saver.batch_insert_mysql(clean_data)  # MySQL双入库

        # 构造返回给前端的统计数据和表格数据
        response_data = {
            'code': 200,
            'msg': '采集全流程执行成功！',
            'stats': {
                'total': total_crawled,  # 原始爬取量
                'valid': valid_count,  # 有效数据量
                'exception': exception_count,  # 异常/丢弃条数
                'rate': success_rate  # 数据有效率
            },
            'data': clean_data,  # 传给前端表格展示的数据
            'csv_file': os.path.basename(csv_path) if csv_path else ""  # 导出的文件名
        }
        return jsonify(response_data)

    except Exception as e:
        return jsonify({'code': 500, 'msg': f'爬虫执行异常: {str(e)}'})


@app.route('/api/download/<filename>')
def download_csv(filename):
    """处理前端一键导出CSV的请求"""
    file_path = os.path.join('data', filename)
    if os.path.exists(file_path):
        return send_file(file_path, as_attachment=True)
    return "文件不存在", 404


if __name__ == '__main__':
    # 启动Web应用，端口默认为5000
    app.run(host='0.0.0.0', port=5001, debug=True)
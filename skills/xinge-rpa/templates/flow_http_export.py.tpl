'''
示例平台-报表模块-HTTP数据导出（单函数从上至下顺序直写标准模板）
'''
import os
import time
import random
import requests
import zbot.log
import zbot.date
import zbot.text
import global_data
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 初始化浏览器对象（顶层保持极简，不抽离多余全局常量与单次 _xxx 私有函数）
web = zweb()


'''
示例平台-报表模块-HTTP数据导出
说明：新项目默认使用下方 5 参数签名；迁入既有信鸽工程时须严格对齐同目录 start_execute.py 与兄弟流程的实际入口参数（如 7 参数含 shop_id/cfg_data、9 参数含 sell_type/content_type/cfg_data 等）及日志写法
#param
    start_date 开始日期 (YYYY-MM-DD)
    end_date 结束日期 (YYYY-MM-DD)
    account 登录账号
    shop_name 店铺名称
    flow_name 流程中文KEY
'''
def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True

    # 1. 获取当前已登录网页并提取会话凭证（严禁写死抓包残留的客户公司/店铺 ID）
    page = web.get_current_page()
    page.goto('https://example.com/merchant/report/list')
    time.sleep(3)
    ck = page.get_cookies()
    cookie_str = ck.str
    tenant_id = ck.dic.get('u_co_id', '')
    user_agent = (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36'
    )

    # 2. 创建本地标准下载目录并按日期循环
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'],
        date=end_date,
        data_platform='示例平台',
        data_module='报表'
    )
    days = zbot.date.opt_difference_date(start_date, end_date)
    for lp_day in range(days + 1):
        tem_date = zbot.date.opt_increment_datetime(
            date_str=start_date,
            duration=lp_day,
            type=DateOptType.ADD,
            mode=DateOptMode.DAY
        )

        # 3. 幂等校验（当天该粒度已执行成功则直接跳过）
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
            continue

        GLV_LOG.p().info(f'{execute_tag}，开始执行下载')
        zd_file_name = get_file_name(
            start_date=tem_date,
            end_date=tem_date,
            file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)

        # 4. 发起导出任务并轮询下载（或使用 page.downlaod / page.httpsend 借浏览器同源会话直下）
        # [方式 A 示例] 同源 GET 下载接口可直接用浏览器原生下载（注意 SDK 原生方法名拼写为 downlaod）：
        # page.downlaod(url=direct_download_url, path=zd_directory, file_name=zd_file_name)
        # [方式 B 示例] 需携带自定义请求头借当前页面同源会话发包或直落盘：
        # page.httpsend(method='GET', func='httpthissend', url=direct_download_url, header=req_headers, filename=file_path, timeout=60)
        # [方式 C 示例] 标准异步创建导出任务 -> 按精确 task_id 轮询 -> 流式下载落盘：
        ts_ms = int(time.time() * 1000)
        export_url = f'https://example.com/api/report/create_export?owner_co_id={tenant_id}&ts___={ts_ms}'
        req_headers = {
            'Accept': 'application/json, text/plain, */*',
            'Content-Type': 'application/json;charset=UTF-8',
            'Cookie': cookie_str,
            'Origin': 'https://example.com',
            'Referer': 'https://example.com/merchant/report/list',
            'User-Agent': user_agent,
        }
        export_payload = {
            'begin_date': tem_date,
            'end_date': tem_date,
            # 若接口涉及加签且当前工程企业 a* 包与本地目录均无现成加签方法，直接将签名变量留空并标注 TODO，严禁 AI 自行硬解：
            # 'sign': sign_val,  # TODO: 请开发者在此补充 sign 加签逻辑
        }
        create_resp = requests.post(export_url, headers=req_headers, json=export_payload, timeout=30)
        create_resp.raise_for_status()
        task_id = zbot.text.extract_content(create_resp.text, r'"task_id"\s*:\s*"?(\d+)"?')
        if not task_id:
            raise ValueError(f'{execute_tag} 提交导出任务未获取到有效 task_id: {create_resp.text[:200]}')

        down_url = ''
        # 注意：影刀 range_iterator(1, 30, 1) 为闭区间，对应 Python range(1, 30 + 1)
        for round_idx in range(1, 30 + 1):
            time.sleep(random.randint(5, 8))
            poll_ts = int(time.time() * 1000)
            poll_url = f'https://example.com/api/report/export_list?_t={poll_ts}'
            poll_resp = requests.get(poll_url, headers=req_headers, timeout=30)
            poll_resp.raise_for_status()
            task_data = zbot.text.convert_json_object(poll_resp.text)
            for item in task_data.get('datas', []):
                if str(item.get('id', '')) != str(task_id):
                    continue
                status = item.get('status', '')
                GLV_LOG.p().info(f'第 {round_idx} 次轮询 task_id={task_id}，状态={status}')
                if status == '导出完成' and item.get('url'):
                    down_url = zbot.text.replace_content(item['url'], r'\u0026', '&')
                    break
            if down_url:
                break

        if not down_url:
            raise TimeoutError(f'{execute_tag} 导出任务 task_id={task_id} 轮询超时未完成')

        file_resp = requests.get(down_url, headers=req_headers, timeout=120)
        file_resp.raise_for_status()
        with open(file_path, 'wb') as f_out:
            f_out.write(file_resp.content)

        # 5. Excel 追加审计列（注意：'RPA日期' 值必须携带前导英文单引号 "'"）
        add_col = {
            'RPA日期': "'" + tem_date,
            '店铺名': shop_name,
            'RPA账号': account,
        }
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path,
            add_col=add_col,
            glv=GLV_Z,
            flow_key=flow_name
        )

        # 6. 数据入库与成功执行记录回写
        data_storage(
            glv=GLV_Z,
            file_path=file_path,
            file_ident=f'{flow_name}_unique',
            split_table='否',
            table_row_sum=zd_row_count,
            table_head_data=zd_gauge_data
        )
        save_msg(
            glv=GLV_Z,
            content='操作成功',
            send='否',
            store='是',
            sign=execute_tag
        )

    return _zd_flow_result


### 测试
if __name__ == '__main__':
    # 本地单文件独立调试示例（请先确保浏览器已处于登录态，并在信鸽客户端 IDE 刷新文件树）
    # global_data.config(['main.py'])
    # _debug_param = 'BASE65:<替换为信鸽后台调试参数>'
    # paramItal(glv=GLV_Z, param=_debug_param)
    # _ok = start(
    #     start_date='2026-03-01',
    #     end_date='2026-03-01',
    #     account='demo_account',
    #     shop_name='示例旗舰店',
    #     flow_name='示例平台-报表模块-HTTP数据导出'
    # )
    # zbot.log.info(f'单文件调试执行结果: {_ok}')
    pass

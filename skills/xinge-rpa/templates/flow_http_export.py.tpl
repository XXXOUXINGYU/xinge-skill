'''
示例平台-报表模块-HTTP异步数据导出标准模板
'''
import os
import time
import random
import requests
import zbot.log
import zbot.date
import zbot.text
import global_data
from global_data import GLV_Z
from zbot.zweb import zweb
import a8499646584401379328.tools.Tool as tools_t
import a8509353705923231744.tool.Tools as Tools
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 平台与模块常量（按实际业务平台与目录层级替换）
PLATFORM_NAME = '示例平台'
MODULE_NAME = '报表'
DEFAULT_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36'
)


def start(start_date, end_date, account, shop_name, flow_name):
    '''
    子流程标准入口
    @param start_date: 开始日期 (YYYY-MM-DD)
    @param end_date: 结束日期 (YYYY-MM-DD)
    @param account: 登录账号
    @param shop_name: 店铺名称
    @param flow_name: 流程中文 KEY（与后台 config.应用流程 及 curr_process 一致）
    @return: bool 流程是否全部执行成功
    '''
    _zd_flow_result = True
    web = zweb()

    # 1. 幂等检查（若按分日/分仓循环下载，请移入循环内并将 uni_ident 设为 '是'）
    execute_tag = f'{account}-{shop_name}-{flow_name}-{start_date}-{end_date}'
    if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='否') == True:
        zbot.log.info(f'{execute_tag} 已执行成功，当前跳过')
        return True

    # 2. 获取当前已登录页面的 Cookie 与动态租户标识（严禁写死抓包残留的公司/店铺 ID）
    cookie_str, cookie_dic = _get_session_cookies(web, sub_domain_url=None)
    tenant_id = cookie_dic.get('u_co_id', '')

    # 3. 创建本地标准落盘目录并生成规范文件名
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'],
        date=end_date,
        data_platform=PLATFORM_NAME,
        data_module=MODULE_NAME
    )
    zd_file_name = Tools.get_file_name(
        start_date=start_date,
        end_date=end_date,
        file_name=f'{PLATFORM_NAME}-{flow_name}-{shop_name}.xlsx'
    )
    file_path = os.path.join(zd_directory, zd_file_name)

    # 4. 提取页面隐藏动态状态令牌（如 ASP.NET __VIEWSTATE / CSRF Token；纯 JSON API 可省略）
    view_state, view_state_gen = _fetch_page_state_tokens(cookie_str, tenant_id)

    # 5. 查询数据总条数并提交异步导出任务
    total_count = _query_data_count(
        cookie_str=cookie_str,
        tenant_id=tenant_id,
        start_date=start_date,
        end_date=end_date,
        view_state=view_state,
        view_state_gen=view_state_gen
    )
    zbot.log.info(f'{flow_name} [{start_date}~{end_date}] 查询记录数: {total_count}')

    task_id = _submit_export_task(
        cookie_str=cookie_str,
        tenant_id=tenant_id,
        start_date=start_date,
        end_date=end_date,
        total_count=total_count,
        view_state=view_state,
        view_state_gen=view_state_gen
    )
    zbot.log.info(f'{flow_name} 已提交导出任务，task_id={task_id}')

    # 6. 按精确 task_id 轮询导出结果并下载文件到本地
    down_url = _poll_export_download_url(cookie_str=cookie_str, tenant_id=tenant_id, task_id=task_id)
    _download_file(cookie_str=cookie_str, down_url=down_url, file_path=file_path)
    zbot.log.info(f'{flow_name} 文件下载完成: {file_path}')

    # 7. Excel 补充标准审计列（注意：'RPA日期' 值必须携带前导英文单引号 "'"）并执行数据入库
    target_date = end_date
    add_col = {
        'RPA日期': "'" + target_date,
        '店铺名': shop_name,
        'RPA账号': account,
    }
    zd_row_count, zd_gauge_data = add_excel_col(
        file_path=file_path,
        add_col=add_col,
        glv=GLV_Z,
        flow_key=flow_name
    )
    data_storage(
        glv=GLV_Z,
        file_path=file_path,
        file_ident=f'{flow_name}_unique',
        split_table='否',
        table_row_sum=zd_row_count,
        table_head_data=zd_gauge_data
    )

    # 8. 记录子粒度幂等成功日志（若无子粒度拆分，外层 start_execute 也会记录流程级日志）
    save_msg(
        glv=GLV_Z,
        content='操作成功',
        send='否',
        store='是',
        sign=execute_tag
    )
    return _zd_flow_result


def _get_ms_timestamp():
    '''生成当前动态毫秒级时间戳（严禁在 URL/Body 中写死抓包时间戳）'''
    return int(time.time() * 1000)


def _get_session_cookies(web, sub_domain_url=None):
    '''
    获取登录态 Cookie
    - sub_domain_url 为空时直接复用 main.py 已登录的当前主页面（禁止关闭主页面）；
    - 若目标报表位于独立子域名需单独激活 Cookie，则打开临时页签并在 finally 中确保关闭。
    '''
    if not sub_domain_url:
        main_page = web.get_current_page()
        ck = main_page.get_cookies()
        return ck.str, ck.dic

    temp_page = None
    try:
        temp_page = web.open(sub_domain_url)
        time.sleep(3)
        ck = temp_page.get_cookies()
        return ck.str, ck.dic
    finally:
        if temp_page is not None:
            temp_page.close()


def _fetch_page_state_tokens(cookie_str, tenant_id):
    '''请求报表页面 HTML 提取动态隐藏令牌（按目标系统实际鉴权机制替换）'''
    url = f'https://example.com/report/page.aspx?owner_co_id={tenant_id}'
    headers = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Cookie': cookie_str,
        'User-Agent': DEFAULT_UA,
    }
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    # 注意：zbot.text.extract_content 未匹配时返回空字符串 '' 而非 None
    view_state = zbot.text.extract_content(resp.text, r'name="__VIEWSTATE".*?value="([^"]+)"')
    view_state_gen = zbot.text.extract_content(resp.text, r'name="__VIEWSTATEGENERATOR".*?value="([^"]+)"')
    return view_state, view_state_gen


def _query_data_count(cookie_str, tenant_id, start_date, end_date, view_state, view_state_gen):
    '''发起列表查询接口获取数据总行数'''
    ts_ms = _get_ms_timestamp()
    url = f'https://example.com/report/page.aspx?owner_co_id={tenant_id}&ts___={ts_ms}&am___=LoadDataToJSON'
    headers = {
        'Accept': '*/*',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Cookie': cookie_str,
        'Origin': 'https://example.com',
        'Referer': f'https://example.com/report/page.aspx?owner_co_id={tenant_id}',
        'User-Agent': DEFAULT_UA,
        'X-Requested-With': 'XMLHttpRequest',
    }
    encoded_vs = tools_t.get_url_en_code(str1=view_state, char='utf-8')
    payload = (
        f'__VIEWSTATE={encoded_vs}'
        f'&__VIEWSTATEGENERATOR={view_state_gen}'
        f'&begin_date={start_date}&end_date={end_date}'
    )
    resp = requests.post(url, headers=headers, data=payload, timeout=30)
    resp.raise_for_status()
    count_str = zbot.text.extract_content(resp.text, r'"DataCount":(\d+)')
    if not count_str:
        raise ValueError(f'查询数据条数失败，响应摘要: {resp.text[:200]}')
    return int(count_str)


def _submit_export_task(cookie_str, tenant_id, start_date, end_date, total_count, view_state, view_state_gen):
    '''提交异步导出请求并返回精确任务 ID（迁移时务必 100% 无损保留源流程 rpt_config 列集合）'''
    ts_ms = _get_ms_timestamp()
    url = f'https://example.com/report/page.aspx?owner_co_id={tenant_id}&ts___={ts_ms}&am___=CreateAsyncExport'
    headers = {
        'Accept': '*/*',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Cookie': cookie_str,
        'Origin': 'https://example.com',
        'Referer': f'https://example.com/report/page.aspx?owner_co_id={tenant_id}',
        'User-Agent': DEFAULT_UA,
        'X-Requested-With': 'XMLHttpRequest',
    }
    encoded_vs = tools_t.get_url_en_code(str1=view_state, char='utf-8')
    payload = (
        f'__VIEWSTATE={encoded_vs}'
        f'&__VIEWSTATEGENERATOR={view_state_gen}'
        f'&dataPageCount={total_count}'
        f'&begin_date={start_date}&end_date={end_date}'
    )
    resp = requests.post(url, headers=headers, data=payload, timeout=30)
    resp.raise_for_status()
    task_id = zbot.text.extract_content(resp.text, r'"id"\s*:\s*"?(\d+)"?')
    if not task_id:
        raise ValueError(f'提交导出任务未获取到有效 task_id，响应摘要: {resp.text[:200]}')
    return task_id


def _poll_export_download_url(cookie_str, tenant_id, task_id, max_rounds=30):
    '''按精确 task_id 轮询异步导出任务列表，直至状态完成并返回下载 URL'''
    headers = {
        'Accept': 'application/json, text/plain, */*',
        'Cookie': cookie_str,
        'Referer': f'https://example.com/report/page.aspx?owner_co_id={tenant_id}',
        'User-Agent': DEFAULT_UA,
        'X-Requested-With': 'XMLHttpRequest',
    }
    # 注意：若从影刀 range_iterator(1, 30, 1) 迁移，影刀为闭区间，对应 range(1, max_rounds + 1)
    for round_idx in range(1, max_rounds + 1):
        time.sleep(random.randint(8, 12))
        ts_ms = _get_ms_timestamp()
        poll_url = f'https://example.com/report/export_task/list.aspx?_t={ts_ms}'
        resp = requests.get(poll_url, headers=headers, timeout=30)
        resp.raise_for_status()
        task_data = zbot.text.convert_json_object(resp.text)
        for item in task_data.get('datas', []):
            if str(item.get('id', '')) != str(task_id):
                continue
            status = item.get('status', '')
            zbot.log.info(f'第 {round_idx} 次轮询 task_id={task_id}，当前状态: {status}')
            if status == '导出完成' and item.get('url'):
                return zbot.text.replace_content(item['url'], r'\u0026', '&')
    raise TimeoutError(f'导出任务 {task_id} 在 {max_rounds} 轮轮询后仍未完成')


def _download_file(cookie_str, down_url, file_path):
    '''流式下载导出文件并写入指定路径'''
    headers = {
        'Accept': '*/*',
        'Cookie': cookie_str,
        'Referer': 'https://example.com/',
        'User-Agent': DEFAULT_UA,
    }
    resp = requests.get(down_url, headers=headers, timeout=120)
    resp.raise_for_status()
    with open(file_path, 'wb') as f_out:
        f_out.write(resp.content)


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
    #     flow_name='示例平台-报表模块-业务数据导出'
    # )
    # zbot.log.info(f'单文件调试执行结果: {_ok}')
    pass

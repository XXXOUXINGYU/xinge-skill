'''
示例平台-报表模块-HTTP数据导出（单函数从上至下顺序直写标准模板）
'''
import os
import time
import random
import requests
from urllib.parse import urlsplit
import zbot.date
import zbot.text
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 初始化浏览器对象（顶层保持极简，不写类型注解、不多余抽常量、不拆单次 _xxx 私有函数）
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
    days = zbot.date.opt_difference_date(start_date, end_date)
    if days < 0:
        raise ValueError(f'{flow_name}，开始日期 {start_date} 晚于结束日期 {end_date}')

    # 1. 获取当前已登录网页并提取会话凭证（动态读取 UA 防 SC002，严禁写死租户/店铺 ID）
    page = web.get_current_page()
    page.goto('https://example.com/merchant/report/list')
    time.sleep(5)
    cookie_str = page.get_cookies().str
    user_agent = page.get_user_agent()

    # 2. 创建本地标准下载目录并按日期循环
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'],
        date=end_date,
        data_platform='示例平台',
        data_module='报表'
    )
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
        if os.path.exists(file_path):
            os.remove(file_path)

        # 4. 发起导出任务并轮询下载（或使用 page.downlaod / page.httpsend 借浏览器同源会话直下）
        # 方式 A、B、C 取实际命中的一种。A 适合浏览器 GET 直链，downlaod 返回后还须验证落盘。
        # try:
        #     dl_res = page.downlaod(url=direct_download_url, path=zd_directory, file_name=zd_file_name)
        # finally:
        #     page.web_data.pop('data', None)
        # GLV_LOG.p().info(f'{execute_tag}，[下载接口] 返回：{str(dl_res)[:300]}')
        # for _ in range(60):
        #     if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        #         break
        #     time.sleep(1)
        # else:
        #     raise TimeoutError(f'{execute_tag}，[下载落盘] 等待文件超时')
        # 方式 B 用同源会话发包直落盘，扩展隔离域代发不等于页面内请求。req_headers 在使用前按真实契约定义。
        # try:
        #     dl_res = page.httpsend(method='GET', func='httpthissend', url=signed_or_free_url, header=req_headers, filename=file_path, timeout=60)
        # finally:
        #     page.web_data.pop('data', None)
        # GLV_LOG.p().info(f'{execute_tag}，[下载接口] 返回：{str(dl_res)[:300]}')
        # for _ in range(60):
        #     if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        #         break
        #     time.sleep(1)
        # else:
        #     raise TimeoutError(f'{execute_tag}，[下载落盘] 等待文件超时')
        # [方式 C 示例] 提交异步导出，按 task_id 轮询，再下载落盘。
        export_url = 'https://example.com/api/report/create_export'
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
            # 签名按现场契约和现有能力处理，见 browser-capture-workflow.md §3。普通免签接口零重放。
        }
        create_resp = requests.post(export_url, headers=req_headers, json=export_payload, timeout=30)
        create_resp.raise_for_status()
        # 非下载接口保留截断响应摘要，禁止打印 req_headers/Cookie。
        GLV_LOG.p().info(f'{execute_tag}，[提交导出] HTTP {create_resp.status_code}，返回：{create_resp.text[:300]}')
        task_id = zbot.text.convert_json_object(create_resp.text).get('task_id')
        if task_id in (None, ''):
            raise ValueError(f'{execute_tag}，[提交导出] 未获取到有效 task_id，返回：{create_resp.text[:200]}')
        GLV_LOG.p().info(f'{execute_tag}，已提交导出任务：task_id={task_id}')

        down_url = ''
        # 注意：影刀 range_iterator(1, 30, 1) 为闭区间，对应 Python range(1, 30 + 1)
        for round_idx in range(1, 31):
            time.sleep(random.randint(5, 8))
            poll_url = 'https://example.com/api/report/export_list'
            poll_resp = requests.get(poll_url, headers=req_headers, timeout=30)
            poll_resp.raise_for_status()
            task_data = zbot.text.convert_json_object(poll_resp.text)
            for item in task_data.get('datas', []):
                if str(item.get('id', '')) != str(task_id):
                    continue
                status = item.get('status', '')
                if status == '导出失败':
                    raise ValueError(f'{execute_tag}，[轮询导出] 任务 task_id={task_id} 导出失败：{str(item)[:200]}')
                # 首轮/每 5 轮/完成时记录状态与脱链响应摘要，避免输出临时下载链接。
                if round_idx == 1 or round_idx % 5 == 0 or status == '导出完成':
                    item_brief = {k: v for k, v in item.items() if k != 'url'}
                    GLV_LOG.p().info(f'{execute_tag}，第 {round_idx} 次轮询 task_id={task_id}，状态={str(status)[:100]}，摘要：{str(item_brief)[:300]}')
                if status == '导出完成' and item.get('url'):
                    down_url = zbot.text.replace_content(item['url'], r'\u0026', '&')
                    break
            if down_url:
                break

        if not down_url:
            raise TimeoutError(f'{execute_tag}，[轮询导出] 任务 task_id={task_id} 轮询超时未完成')

        # 文件下载接口不打印二进制响应体，打印状态码/元信息后落盘校验文件大小与文件头
        # 同域或同注册父域且非预签名直链保留会话头；外域 OSS 或带预签名参数直链仅传 User-Agent。
        dl_parsed = urlsplit(down_url)
        dl_host = (dl_parsed.hostname or '').lower()
        orig_host = (urlsplit(req_headers['Origin']).hostname or '').lower()
        dl_parts = [p for p in dl_host.split('.') if p]
        orig_parts = [p for p in orig_host.split('.') if p]
        multi_tlds = {'com.cn', 'net.cn', 'org.cn', 'gov.cn', 'co.uk', 'com.hk', 'com.tw'}
        dl_suffix_n = 3 if len(dl_parts) >= 3 and '.'.join(dl_parts[-2:]) in multi_tlds else 2
        orig_suffix_n = 3 if len(orig_parts) >= 3 and '.'.join(orig_parts[-2:]) in multi_tlds else 2
        same_site = bool(dl_host and orig_host) and (
            dl_host == orig_host
            or (
                len(dl_parts) >= dl_suffix_n
                and len(orig_parts) >= orig_suffix_n
                and not dl_parts[-1].isdigit()
                and dl_parts[-dl_suffix_n:] == orig_parts[-orig_suffix_n:]
            )
        )
        dl_query_low = dl_parsed.query.lower()
        is_presigned = any(k in dl_query_low for k in ('signature=', 'x-amz-signature=', 'ossaccesskeyid=', 'q-signature='))
        download_headers = req_headers if (same_site and not is_presigned) else {'User-Agent': user_agent}
        file_resp = requests.get(down_url, headers=download_headers, timeout=120)
        file_resp.raise_for_status()
        GLV_LOG.p().info(f'{execute_tag}，[下载接口] status={file_resp.status_code}，size={len(file_resp.content)}')
        with open(file_path, 'wb') as f_out:
            f_out.write(file_resp.content)
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            raise ValueError(f'{execute_tag}，[下载落盘] 文件不存在或为空：{file_path}')
        with open(file_path, 'rb') as f_head:
            head_bytes = f_head.read(300).lstrip(b'\xef\xbb\xbf \t\r\n')
        if head_bytes.startswith((b'{', b'[', b'<')):
            raise ValueError(f'{execute_tag}，[下载落盘] 响应为 JSON 或网页，请核对登录态与任务状态')
        GLV_LOG.p().info(f'{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes）')

        # 5. Excel 追加审计列（分天单日/累计快照用 "'" + 日期，区间范围用 f"'{start_date}~{end_date}"；严禁传非空 str_col/flow_key 或 end_excel=True；下载 .csv 防科学计数法须先用 csv+openpyxl 全文本 '@' 转 .xlsx）
        add_col = {
            'RPA日期': "'" + tem_date,
            '店铺名': shop_name,
            'RPA账号': account,
        }
        zd_row_count, zd_gauge_data = add_excel_col(
            file_path=file_path,
            add_col=add_col,
            glv=GLV_Z
        )
        if zd_row_count < 2:
            GLV_LOG.p().warning(f'{execute_tag}，当前表格仅表头无有效数据行，data_storage 将跳过入库')

        # 6. 数据入库与成功执行记录回写（严格透传 table_row_sum / table_head_data 满足官方 RP004-K）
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
        GLV_LOG.p().info(f'{execute_tag}，处理完成，总行数={zd_row_count}（有效数据 {max(0, zd_row_count - 1)} 条）')

    return _zd_flow_result


### 测试（提交前保持全注释防 PY008；信鸽 IDE 取消注释只删 '#'，须紧贴 '#' 无空格）
### 模式 A（免后台 param 仅测下载与补列：选中下方模式 A 整块一键取消注释直跑；本机无 WPS 时自动降级 openpyxl 模拟补列）：
#if __name__ == '__main__':
#    import datetime, global_data, time, winreg, openpyxl
#    global_data.config(['main.py'])
#    GLV_Z.update({'_glv_directory': GLV_Z.get('_glv_directory', r'C:\RPA下载'), '_glv_rowNum': 1, '_glv_数据存储': {'way': 0}, '_glv_otherData': {}})
#    save_msg = lambda *a, **kw: True; data_storage = lambda *a, **kw: None
#    try: winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'ket.Application').Close()
#    except OSError:
#        def add_excel_col(file_path, add_col, glv, sheet_name='', excel_head_row=1, del_excel_before=0, del_excel_after=0, **kw):
#            wb = openpyxl.load_workbook(file_path); ws = wb[sheet_name] if sheet_name else wb.active
#            if del_excel_before > 0 and ws.max_row > del_excel_before + excel_head_row: ws.delete_rows(1, del_excel_before)
#            if del_excel_after > 0 and ws.max_row > del_excel_after + excel_head_row: ws.delete_rows(ws.max_row - del_excel_after + 1, del_excel_after)
#            hdr = [ws.cell(excel_head_row, c).value for c in range(1, ws.max_column + 1)]; base = ws.max_column + 1
#            for i, (k, v) in enumerate(list(dict(add_col, 时间戳=time.strftime('%Y-%m-%d %H:%M:%S')).items()) if ws.max_row > excel_head_row and '时间戳' not in hdr else []):
#                sv = v[1:] if isinstance(v, str) and v.startswith("'") else ('' if v is None else str(v))
#                for r in range(excel_head_row, ws.max_row + 1): ws.cell(r, base + i, k if r == excel_head_row else sv).number_format = '@'
#            wb.save(file_path); rc = ws.max_row; wb.close(); return rc, (hdr[0] if len(hdr) == 1 else hdr)
#    _d = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
#    _ok = start(_d, _d, 'demo_account', '示例旗舰店', '示例平台-报表模块-HTTP数据导出')
#    GLV_LOG.p().info(f'单文件调试结果: {_ok}')
### 模式 B（真实账号调试）用下方两行替换模式 A 的 GLV_Z.update 行。默认禁写，保留所有保护。
### 明确授权真入库且 WPS 可用时，保留 paramItal，同步移除三处保护（含两项函数覆写）。
### 删除整行 save_msg / data_storage 覆写，删除 way=0 覆写，删除 GLV_Z.pop('_glv_robotId', None)。
#    from a8509353705923231744.param_module import paramItal
#    paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>'); GLV_Z['_glv_数据存储'] = {'way': 0}; GLV_Z.pop('_glv_robotId', None)

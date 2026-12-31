'''
示例平台-数据看板-API分页拉取转Excel（单函数从上至下顺序直写标准模板）
'''
import os
import time
import json
import zbot.date
from decimal import Decimal
from openpyxl import Workbook
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, DateOptType, DateOptMode
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage, LIST_dic_list
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 初始化浏览器对象（顶层保持极简，不写类型注解、不多余抽常量、不拆单次 _xxx 私有函数）
web = zweb()


'''
示例平台-数据看板-API分页拉取转Excel
说明：本模板仅用于对齐外层骨架与贵司原生风格（单函数顺序直写、幂等补列入库、openpyxl 全文本 '@' 防科学计数法与模式 A 调试桩）。
内部取数与拼表逻辑请完全按真实接口灵活编写（如单接口汇总卡片、多接口合并写表、整段或无周期累计快照均无需生搬硬套 while 分页、按天循环或 LIST_dic_list）。
新项目默认使用下方 5 参数签名；迁入既有信鸽工程时须严格对齐同目录 start_execute.py 与兄弟流程的实际入口参数及日志写法。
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

    # 1. 获取当前已登录网页并跳转通用入口页（严禁写死含商户/租户 ID 的路径段；动态读取 UA 防 SC002）
    page = web.get_current_page()
    page.goto('https://example.com/merchant/analytics')
    time.sleep(5)
    user_agent = page.get_user_agent()

    # 2. 创建本地标准下载目录并按日期循环
    zd_directory = folder_create(
        directory=GLV_Z['_glv_directory'],
        date=end_date,
        data_platform='示例平台',
        data_module='数据看板'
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

        GLV_LOG.p().info(f'{execute_tag}，开始执行拉取')
        zd_file_name = get_file_name(
            start_date=tem_date,
            end_date=tem_date,
            file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        if os.path.exists(file_path):
            os.remove(file_path)

        # 4. 借用当前浏览器同源会话分页拉取 JSON 数据（每次 httpsend 须在 finally 清理 web_data 防字典污染）
        req_headers = {
            'Accept': 'application/json, text/plain, */*',
            'Content-Type': 'application/json;charset=UTF-8',
            'Origin': 'https://example.com',
            'Referer': 'https://example.com/merchant/analytics',
            'User-Agent': user_agent,
        }
        all_rows = []
        page_num = 1
        page_size = 100
        last_page = None
        total = None
        while True:
            payload = {
                'startDate': tem_date,
                'endDate': tem_date,
                'pageNum': page_num,
                'pageSize': page_size,
            }
            try:
                raw_resp = page.httpsend(
                    method='POST',
                    func='httpthissend',
                    url='https://example.com/api/analytics/list',
                    header=req_headers,
                    body=json.dumps(payload, ensure_ascii=False),
                    timeout=30,
                )
            finally:
                page.web_data.pop('data', None)

            if not raw_resp:
                raise ValueError(f'{execute_tag}，[第{page_num}页查询] 响应为空，请核实登录与接口状态')
            resp_json = json.loads(raw_resp) if isinstance(raw_resp, str) else raw_resp
            if not isinstance(resp_json, dict) or str(resp_json.get('code')) not in ('0', '200'):
                raise ValueError(f'{execute_tag}，[第{page_num}页查询] 接口返回异常：{str(raw_resp)[:200]}')
            data_obj = resp_json.get('data')
            if not isinstance(data_obj, dict) or not isinstance(data_obj.get('list'), list):
                raise ValueError(f'{execute_tag}，[第{page_num}页查询] 缺少预期明细列表：{str(raw_resp)[:200]}')
            page_items = data_obj['list']
            raw_total = data_obj.get('total')
            if raw_total not in (None, ''):
                parsed_total = int(raw_total)
                if parsed_total > 0 or total is None:
                    total = parsed_total
            if (
                page_num == 1
                or page_num % 5 == 0
                or not page_items
                or len(page_items) < page_size
                or (total is not None and len(all_rows) + len(page_items) >= total)
            ):
                GLV_LOG.p().info(f'{execute_tag}，[第{page_num}页查询] 返回 {len(page_items)} 条，总数={total}，响应：{str(raw_resp)[:300]}')
            if page_items and page_items == last_page:
                if total is None:
                    break
                if len(all_rows) < total:
                    raise ValueError(f'{execute_tag}，[第{page_num}页查询] 未取满总数({len(all_rows)}/{total})却重复返回同一页，请核实分页参数')
                break
            all_rows.extend(page_items)
            if not page_items:
                if total is not None and total > 0 and not all_rows:
                    raise ValueError(f'{execute_tag}，[第{page_num}页查询] 接口声明总数={total}但明细列表为空，请核对列表字段')
                break
            if total is not None and len(all_rows) >= total:
                break
            if total is None and len(page_items) < page_size:
                break
            last_page = page_items
            page_num += 1
            time.sleep(0.5)

        if not all_rows:
            GLV_LOG.p().info(f'{execute_tag}，当日无业务明细数据，跳过写表并记录完成')
            save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)
            continue

        # 5. 对照页面 UI 展示格式还原每列值（选项 B 入库友好口径：百分比 0.3637 -> '36.37%'、金额补齐界面固定小数位如 '12345.00' / 分转元、去掉千分位 ',' 与 '¥' 方便数据库/观远 BI 计算）
        # 注：禁止直接把 API 原始未格式化比例小数或裸 str(float) 塞入表格（Python 对 <1e-4 调 str() 会产生 '4.47e-05' 科学计数法！）
        for row_item in all_rows:
            if row_item.get('pay_amt') not in (None, ''):
                row_item['pay_amt'] = f"{Decimal(str(row_item['pay_amt'])):.2f}"
            if row_item.get('pay_rate') not in (None, ''):
                row_item['pay_rate'] = f"{Decimal(str(row_item['pay_rate'])) * 100:.2f}%"

        field_keys = ['stat_date', 'item_id', 'item_name', 'pay_amt', 'pay_cnt', 'pay_rate']
        header_cols = ['统计日期', '商品ID', '商品名称', '成交金额', '成交件数', '成交转化率']
        table_rows = LIST_dic_list(
            lst=all_rows,
            dic_arr=field_keys,
            col_arr=header_cols,
            defed='',
            append={},
            def_str='否',
        )
        wb = Workbook()
        ws = wb.active
        for row_idx, row_vals in enumerate(table_rows, start=1):
            for col_idx, val in enumerate(row_vals, start=1):
                cell_text = '' if val is None else (format(Decimal(str(val)), 'f') if isinstance(val, float) else str(val))
                cell = ws.cell(row=row_idx, column=col_idx, value=cell_text)
                cell.data_type = 's'
                cell.number_format = '@'
        wb.save(file_path)
        wb.close()
        GLV_LOG.p().info(f'{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes，共 {len(all_rows)} 条明细）')

        # 6. Excel 追加审计列（分天单日/累计快照用 "'" + 日期，区间范围用 f"'{start_date}~{end_date}"；严禁传非空 str_col/flow_key 或 end_excel=True，严禁手写 openpyxl 补列分支绕过官方 add_excel_col）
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

        # 7. 数据入库与成功执行记录回写（严格透传 table_row_sum / table_head_data 满足官方 RP004-K）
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
### 模式 A（免后台 param 仅测拉取、建表与补列：选中下方模式 A 整块一键取消注释直跑；本机无 WPS 时自动降级 openpyxl 模拟补列）：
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
#    _ok = start(_d, _d, 'demo_account', '示例旗舰店', '示例平台-数据看板-API分页拉取转Excel')
#    GLV_LOG.p().info(f'单文件调试结果: {_ok}')
### 模式 B（真实账号调试）用下方两行替换模式 A 的 GLV_Z.update 行。默认禁写，保留所有保护。
### 明确授权真入库且 WPS 可用时，保留 paramItal，同步移除三处保护（含两项函数覆写）。
### 删除整行 save_msg / data_storage 覆写，删除 way=0 覆写，删除 GLV_Z.pop('_glv_robotId', None)。
#    from a8509353705923231744.param_module import paramItal
#    paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>'); GLV_Z['_glv_数据存储'] = {'way': 0}; GLV_Z.pop('_glv_robotId', None)

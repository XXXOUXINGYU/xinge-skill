'''
示例平台-数据看板-API分页拉取转Excel（单函数从上至下顺序直写标准模板）
'''
import os
import time
import json
import zbot.date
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

            resp_text = raw_resp if isinstance(raw_resp, str) else json.dumps(raw_resp, ensure_ascii=False)
            # 非文件下载接口必打截断响应摘要（首轮、每 5 页或异常时打印，防 MT003 刷屏）
            if page_num == 1 or page_num % 5 == 0:
                GLV_LOG.p().info(f'{execute_tag}，[第{page_num}页查询] 响应：{resp_text[:300]}')
            resp_json = json.loads(resp_text) if isinstance(raw_resp, str) else raw_resp
            if not isinstance(resp_json, dict) or resp_json.get('code') not in (0, 200, '0', '200'):
                raise ValueError(f'{execute_tag}，[第{page_num}页查询] 接口返回异常：{resp_text[:200]}')

            data_obj = resp_json.get('data') or {}
            page_items = data_obj.get('list') or []
            all_rows.extend(page_items)
            total = int(data_obj.get('total') or 0)
            if not page_items or len(page_items) < page_size or (total > 0 and len(all_rows) >= total):
                break
            page_num += 1
            time.sleep(0.5)

        if not all_rows:
            GLV_LOG.p().info(f'{execute_tag}，当日无业务明细数据，跳过写表并记录完成')
            save_msg(glv=GLV_Z, content='操作成功', send='否', store='是', sign=execute_tag)
            continue

        # 5. 使用官方 LIST_dic_list（对应影刀 06LIST转数组）映射表头，并用 openpyxl 全文本格式落盘防科学计数法
        # 注：openpyxl 写盘时 LIST_dic_list 传 def_str='否'，再统一转 str 并设 cell.number_format = '@'（绝不露字面单引号，MySQL varchar 与观远 BI 通吃）
        field_keys = ['stat_date', 'item_id', 'item_name', 'pay_amt', 'pay_cnt']
        header_cols = ['统计日期', '商品ID', '商品名称', '成交金额', '成交件数']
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
                cell = ws.cell(row=row_idx, column=col_idx, value='' if val is None else str(val))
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
### 模式 A（免后台 param 仅测拉取、建表与补列：选中下方连续 8 行一键取消注释直跑；外层 __main__ 防 main.py 导入误执行）：
#if __name__ == '__main__':
#    import datetime, global_data
#    global_data.config(['main.py'])
#    GLV_Z.update({'_glv_directory': GLV_Z.get('_glv_directory', r'C:\RPA下载'), '_glv_rowNum': 1, '_glv_数据存储': {'way': 0}, '_glv_otherData': {}})
#    save_msg = lambda *a, **kw: True
#    _d = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%Y-%m-%d')
#    _ok = start(_d, _d, 'demo_account', '示例旗舰店', '示例平台-数据看板-API分页拉取转Excel')
#    GLV_LOG.p().info(f'单文件调试结果: {_ok}')
### 模式 B（有后台 BASE65 参数测真实账号：将上方 GLV_Z.update 行换为下方两行；默认免查线上幂等、保留 save_msg 覆写与 way=0 防污染正式库，真测入库再删）：
#    from a8509353705923231744.param_module import paramItal
#    paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>'); GLV_Z['_glv_数据存储'] = {'way': 0}; GLV_Z.pop('_glv_robotId', None)

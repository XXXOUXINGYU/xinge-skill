'''
示例平台-报表模块-网页UI自动化导出（单函数从上至下顺序直写标准模板）
'''
import os
import time
import zbot.file
import zbot.date
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, PathType, ClickType, DateOptType, DateOptMode
import a8499646584401379328.change_chrome as tools_chrome
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 初始化浏览器对象（顶层保持极简，不写类型注解、不多余抽常量、不拆单次 _xxx 私有函数）
web = zweb()


'''
示例平台-报表模块-网页UI自动化导出
仅用于用户指定的 UI 交互或已确认无可用数据接口的导出。抓包受阻不能自行改为 UI 流程。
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

    # 1. 创建本地标准下载目录并按日期循环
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

        # 2. 幂等校验（已执行则跳过）
        execute_tag = f'{account}-{shop_name}-{flow_name}-{tem_date}'
        if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='是') == True:
            GLV_LOG.p().info(f'{execute_tag}，已执行过，跳过')
            continue

        GLV_LOG.p().info(f'{execute_tag}，开始执行页面导出')
        zd_file_name = get_file_name(
            start_date=tem_date,
            end_date=tem_date,
            file_name=f'示例平台-{flow_name}-{shop_name}.xlsx'
        )
        file_path = os.path.join(zd_directory, zd_file_name)
        if os.path.exists(file_path):
            os.remove(file_path)

        # 3. 打开临时报表页签顺序执行筛选与导出，并在 finally 中严格关闭临时页签
        work_page = None
        try:
            work_page = web.open('https://example.com/merchant/report/export')
            time.sleep(5)

            # 3.1 填写日期筛选条件并点击查询（优先使用简洁稳定的 XPATH）
            xpath_start_input = '//input[@placeholder="开始日期"]'
            xpath_end_input = '//input[@placeholder="结束日期"]'
            xpath_query_btn = '//button[normalize-space()="查询"]'
            xpath_export_btn = '//button[normalize-space()="导出报表"]'

            if not work_page.exist_element(path=xpath_start_input, type=PathType.XPATH):
                raise RuntimeError(f'{execute_tag}，[筛选定位] 未检测到报表筛选输入框，请检查登录态或页面加载状态')

            work_page.get_element(path=xpath_start_input, type=PathType.XPATH).input(value=tem_date)
            work_page.get_element(path=xpath_end_input, type=PathType.XPATH).input(value=tem_date)
            work_page.get_element(path=xpath_query_btn, type=PathType.XPATH).click(type=ClickType.Manual)
            time.sleep(3)

            # 3.2 触发导出并处理跨 iframe 确认弹窗（ZPATH 的 "zd-iframe-idx" 须为 iframe 节点顶层键）
            work_page.get_element(path=xpath_export_btn, type=PathType.XPATH).click(type=ClickType.Manual)
            time.sleep(1)

            zpath_confirm_btn = [
                {'name': 'iframe', 'selectd': ['id'], 'zd-iframe-idx': 0, 'attr': {'id': 'report-frame'}},
                {'name': 'button', 'selectd': ['class'], 'attr': {'class': 'btn-confirm-export'}},
            ]
            if work_page.exist_element(path=zpath_confirm_btn, type=PathType.ZPATH):
                work_page.get_element(path=zpath_confirm_btn, type=PathType.ZPATH).click(type=ClickType.Manual)
            GLV_LOG.p().info(f'{execute_tag}，已触发页面导出，等待文件落盘')

            # 3.3 接管 Chrome 另存为对话框并等待文件落盘（若能拿直链也可用 work_page.downlaod(url=..., path=zd_directory, file_name=zd_file_name)）
            tools_chrome.handle_download_box(path=file_path, s='save', timeout=15, wait_time=120)
            if not os.path.exists(file_path):
                zbot.file.wait_file(filepath=file_path, timeout=60)
            if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
                raise FileNotFoundError(f'{execute_tag}，[下载落盘] 等待导出文件落盘超时或文件为空：{file_path}')
            with open(file_path, 'rb') as f_head:
                head_bytes = f_head.read(300).lstrip(b'\xef\xbb\xbf \t\r\n')
            if head_bytes.startswith((b'{', b'[', b'<')):
                raise ValueError(f'{execute_tag}，[下载落盘] 响应为 JSON 或网页，请核对登录态与导出权限')
            GLV_LOG.p().info(f'{execute_tag}，文件已落盘：{file_path}（{os.path.getsize(file_path)} bytes）')
        finally:
            if work_page is not None:
                work_page.close()

        # 4. Excel 追加审计列（单日 'RPA日期' 须带前导 "'"；严禁传非空 str_col/flow_key 或 end_excel=True）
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

        # 5. 数据入库与成功执行记录回写（严格透传 table_row_sum / table_head_data 满足官方 RP004-K）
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
#    _ok = start(_d, _d, 'demo_account', '示例旗舰店', '示例平台-报表模块-网页UI自动化导出')
#    GLV_LOG.p().info(f'单文件调试结果: {_ok}')
### 模式 B（真实账号调试）用下方两行替换模式 A 的 GLV_Z.update 行。默认禁写，保留所有保护。
### 明确授权真入库且 WPS 可用时，保留 paramItal，同步移除三处保护（含两项函数覆写）。
### 删除整行 save_msg / data_storage 覆写，删除 way=0 覆写，删除 GLV_Z.pop('_glv_robotId', None)。
#    from a8509353705923231744.param_module import paramItal
#    paramItal(glv=GLV_Z, param='BASE65:<替换为信鸽后台调试参数>'); GLV_Z['_glv_数据存储'] = {'way': 0}; GLV_Z.pop('_glv_robotId', None)

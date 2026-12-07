'''
示例平台-报表模块-网页UI自动化导出标准模板
'''
import os
import time
import zbot.log
import zbot.file
import zbot.date
import global_data
from global_data import GLV_Z
from zbot.zweb import zweb
from zbot.by import PathType, ClickType
import a8499646584401379328.change_chrome as tools_chrome
import a8509353705923231744.tool.Tools as Tools
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 平台、模块与页面常量（按实际业务页面与选择器替换）
PLATFORM_NAME = '示例平台'
MODULE_NAME = '报表'
REPORT_PAGE_URL = 'https://example.com/merchant/report/export'

# 标准 XPATH 选择器定义（无跨 iframe 场景优先使用简洁稳定的 XPATH）
XPATH_START_DATE_INPUT = '//input[@placeholder="开始日期"]'
XPATH_END_DATE_INPUT = '//input[@placeholder="结束日期"]'
XPATH_QUERY_BUTTON = '//button[normalize-space()="查询"]'
XPATH_EXPORT_BUTTON = '//button[normalize-space()="导出报表"]'

# 跨 iframe 场景可使用信鸽 ZPATH 层级数组（"zd-iframe-idx" 为 iframe 节点顶层键，穿透内嵌 iframe）
ZPATH_CONFIRM_EXPORT_BTN = [
    {'name': 'iframe', 'selectd': ['id'], 'zd-iframe-idx': 0, 'attr': {'id': 'report-frame'}},
    {'name': 'button', 'selectd': ['class'], 'attr': {'class': 'btn-confirm-export'}},
]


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

    # 1. 幂等检查（若按分日循环下载，请移入日期循环内并将 uni_ident 设为 '是'）
    execute_tag = f'{account}-{shop_name}-{flow_name}-{start_date}-{end_date}'
    if deter_exe_msg(glv=GLV_Z, sign=execute_tag, uni_ident='否') == True:
        zbot.log.info(f'{execute_tag} 已执行成功，当前跳过')
        return True

    # 2. 创建本地标准落盘目录与目标文件路径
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

    # 3. 打开临时业务工作页签执行 UI 筛选与导出，并在 finally 中严格关闭临时页签
    work_page = None
    try:
        work_page = web.open(REPORT_PAGE_URL)
        time.sleep(5)
        _fill_filter_and_query(work_page, start_date=start_date, end_date=end_date)
        _trigger_export_and_save_file(work_page, file_path=file_path)
    finally:
        if work_page is not None:
            work_page.close()

    zbot.log.info(f'{flow_name} UI 导出文件已落盘: {file_path}')

    # 4. Excel 补充标准审计列（'RPA日期' 必须携带前导英文单引号 "'"）并执行数据入库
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

    # 5. 记录幂等成功标记
    save_msg(
        glv=GLV_Z,
        content='操作成功',
        send='否',
        store='是',
        sign=execute_tag
    )
    return _zd_flow_result


def _fill_filter_and_query(page, start_date, end_date):
    '''在页面填写日期筛选条件并点击查询'''
    if not page.exist_element(path=XPATH_START_DATE_INPUT, type=PathType.XPATH):
        raise RuntimeError('未检测到报表筛选输入框，请检查登录态或页面加载状态')

    page.get_element(path=XPATH_START_DATE_INPUT, type=PathType.XPATH).input(value=start_date)
    page.get_element(path=XPATH_END_DATE_INPUT, type=PathType.XPATH).input(value=end_date)
    page.get_element(path=XPATH_QUERY_BUTTON, type=PathType.XPATH).click(type=ClickType.Manual)
    time.sleep(3)


def _trigger_export_and_save_file(page, file_path):
    '''点击导出按钮并接管浏览器“另存为”对话框等待文件下载完成'''
    if os.path.exists(file_path):
        zbot.file.remove(file_path)

    page.get_element(path=XPATH_EXPORT_BUTTON, type=PathType.XPATH).click(type=ClickType.Manual)
    time.sleep(1)

    # 若存在跨 iframe 二次确认弹窗，通过 ZPATH 点击确认
    if page.exist_element(path=ZPATH_CONFIRM_EXPORT_BTN, type=PathType.ZPATH):
        page.get_element(path=ZPATH_CONFIRM_EXPORT_BTN, type=PathType.ZPATH).click(type=ClickType.Manual)

    # 接管 Chrome 另存为对话框输入完整保存路径并等待落盘
    tools_chrome.handle_download_box(path=file_path, s='save', timeout=15, wait_time=120)
    if not os.path.exists(file_path):
        zbot.file.wait_file(filepath=file_path, timeout=60)
    if not os.path.exists(file_path):
        raise FileNotFoundError(f'等待导出文件落盘超时: {file_path}')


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

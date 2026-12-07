'''
示例平台-报表模块-网页UI自动化导出（单函数从上至下顺序直写标准模板）
'''
import os
import time
import zbot.log
import zbot.file
import zbot.date
import global_data
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG, PathType, ClickType, DateOptType, DateOptMode
import a8499646584401379328.change_chrome as tools_chrome
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.tool.Tools import get_file_name
from a8509353705923231744.create_folder import folder_create
from a8509353705923231744.excel_module import add_excel_col
from a8509353705923231744.data_module import data_storage
from a8509353705923231744.message_module import deter_exe_msg, save_msg

# 初始化浏览器对象（顶层保持极简，不抽离多余全局常量与单次 _xxx 私有函数）
web = zweb()


'''
示例平台-报表模块-网页UI自动化导出
说明：仅在纯页面交互导出场景使用（注意：若目标存在 HTTP 导出接口但涉及平台加签且无现成企业包方法，严禁退化为脆弱 UI 点击流，应使用 flow_http_export 搭好完整顺序请求框架并将签名留空标注 # TODO: 请开发者在此补充加签逻辑）
#param
    start_date 开始日期 (YYYY-MM-DD)
    end_date 结束日期 (YYYY-MM-DD)
    account 登录账号
    shop_name 店铺名称
    flow_name 流程中文KEY
'''
def start(start_date, end_date, account, shop_name, flow_name):
    _zd_flow_result = True

    # 1. 创建本地标准下载目录并按日期循环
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
            zbot.file.remove(file_path)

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
                raise RuntimeError('未检测到报表筛选输入框，请检查登录态或页面加载状态')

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

            # 3.3 接管 Chrome 另存为对话框并等待文件落盘（若能拿直链也可用 work_page.downlaod(url=..., path=zd_directory, file_name=zd_file_name)）
            tools_chrome.handle_download_box(path=file_path, s='save', timeout=15, wait_time=120)
            if not os.path.exists(file_path):
                zbot.file.wait_file(filepath=file_path, timeout=60)
            if not os.path.exists(file_path):
                raise FileNotFoundError(f'等待导出文件落盘超时: {file_path}')
        finally:
            if work_page is not None:
                work_page.close()

        # 4. Excel 追加审计列（注意：'RPA日期' 值必须携带前导英文单引号 "'"）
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

        # 5. 数据入库与成功执行记录回写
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
    #     flow_name='示例平台-报表模块-网页UI自动化导出'
    # )
    # zbot.log.info(f'单文件调试执行结果: {_ok}')
    pass

'''
信鸽 RPA 应用主控入口（参数解析 -> 账号循环与幂等 -> 平台登录 -> 子流程分发）
启动命令: python main.py "<param_json>" "<executeId>"
'''
import sys
import time
import zbot.log
import zbot.text
import global_data
import start_execute
from zbot.zweb import zweb
from zbot.by import GLV_Z, GLV_LOG
from a8509353705923231744.param_module import paramItal
from a8509353705923231744.message_module import deter_exe_msg, save_msg
# 按目标平台从当前工程已安装的登录指令集（如 a8509782927837839360）导入对应登录函数，例如：
# from a8509782927837839360.<platform_login_module> import <platform_login_func>

# 初始化浏览器对象
web = zweb()


def main(args):
    '''
    主控调度方法
    @param args: 信鸽后台下发的 JSON 参数字符串
    '''
    login_account_status = False

    # 1. 解析信鸽后台入参并初始化 GLV_Z 全局字典
    zbot.log.info('接收到信鸽调度入参，开始初始化全局配置')
    param = zbot.text.convert_json_object(args)
    data = param['params'][0]['value']
    paramItal(glv=GLV_Z, param=data)

    # 2. 遍历账号列表执行登录与取数流程
    account_list = GLV_Z.get('_glv_账号列表', [])
    for account_item in account_list:
        p_account = account_item['account']
        p_password = account_item['password']
        p_shop_name = account_item['shopName']
        p_shop_num = account_item.get('shopNum', '')
        p_data_range = account_item.get('dataRange', '全部')
        p_config = zbot.text.convert_json_object(account_item['config'])
        app_process = p_config.get('应用流程', '')

        if not app_process:
            zbot.log.warning(f'{p_account} 未配置应用流程，跳过')
            continue

        # 3. 账号级当前周期幂等检查（True 表示已执行成功）
        if deter_exe_msg(glv=GLV_Z, sign=p_account) == True:
            zbot.log.info(f'{p_account} 当前周期已执行成功，跳过')
            continue

        # 4. 执行平台登录（兼容各登录指令集函数的 dict、二元/三元 tuple 返回值）
        single_login = p_config.get('单个店铺', '否')
        # TODO: 请将下方占位替换为当前工程已安装的平台登录函数调用，例如：
        # raw_res = <platform_login_func>(account=p_account, password=p_password, single=single_login)
        raw_res = {'zd_login_result': False, 'page': None}
        if isinstance(raw_res, dict):
            zd_login_result = bool(raw_res.get('zd_login_result', raw_res.get('login_status', False)))
            login_page = raw_res.get('page', raw_res.get('web_page'))
        elif isinstance(raw_res, tuple) and len(raw_res) >= 2:
            zd_login_result, login_page = bool(raw_res[0]), raw_res[1]
        else:
            zd_login_result, login_page = bool(raw_res), None

        if not zd_login_result:
            err_msg = f'{p_account} 登录失败，请检查账号凭证或验证状态'
            zbot.log.error(err_msg)
            save_msg(glv=GLV_Z, sign=p_account, state='失败', send='是', store='是', content=err_msg)
            login_account_status = True
            if login_page is not None:
                login_page.close()
            continue

        # 5. 分发调用 start_execute 执行业务子流程（若目标平台需 shop_id / p_config 可一并透传）
        try:
            GLV_LOG.p().info(f'{p_account} ({p_shop_name}) 开始执行子流程调度')
            _result = start_execute.start(
                account=p_account,
                shop_name=p_shop_name,
                data_range=p_data_range,
                app_process=app_process
            )
            GLV_LOG.p().info(f'{p_account} ({p_shop_name}) 子流程调度结束，结果: {_result}')
            if _result == True:
                save_msg(glv=GLV_Z, sign=p_account, state='成功', send='否', store='是', content='操作成功')
        finally:
            if login_page is not None:
                login_page.close()
        time.sleep(5)

    if login_account_status:
        raise ValueError('存在登录失败的账号记录，请检查运行日志')


if __name__ == '__main__':
    pm = sys.argv
    global_data.config(pm)
    if len(pm) > 1:
        main(pm[1])
    else:
        # 本地联调时可临时构造 '{"params":[{"value":"BASE65:<替换为信鸽后台调试参数>"}]}' 传入 main()
        zbot.log.error(f'缺少启动入参: {pm}')

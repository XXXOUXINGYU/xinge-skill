'''
信鸽 RPA 子流程统一调度与异常重试入口
'''
from zbot.by import GLV_Z, GLV_LOG
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg
# import r_example_report


def start(account='', shop_name='', data_range='全部', app_process=''):
    '''
    按账号配置的 app_process 依次调度各业务子流程，支持整体异常重试
    @param account: 当前登录账号
    @param shop_name: 当前店铺名称
    @param data_range: 数据范围
    @param app_process: 逗号分隔的待执行流程中文 KEY 列表
    @return: bool 所有应执行子流程是否全部成功
    '''
    _zd_result = True
    err_status = True
    err_msg = None
    retry = int(GLV_Z.get('_glv_retry', 2))
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'

    for idx in range(retry):
        try:
            #=================================1、示例平台-报表模块-HTTP数据导出==============================================
            # result = dete_exec_msg_sub(
            #     glvc=GLV_Z,
            #     shop_sign=shop_unique_tag,
            #     app_process=app_process,
            #     curr_process='示例平台-报表模块-HTTP数据导出'
            # )
            # zd_opt_key = result['zd_opt_key']
            # if result['zd_opt_result'] == False:
            #     GLV_LOG.p().info(f'{account}-开始执行-{zd_opt_key}')
            #     flow_ok = r_example_report.start(start_date, end_date, account, shop_name, zd_opt_key)
            #     if flow_ok == True:
            #         save_msg(glv=GLV_Z, store='是', content='操作成功', sign=f'{shop_unique_tag}-{zd_opt_key}')
            #     else:
            #         _zd_result = False
            # else:
            #     GLV_LOG.p().info(f'{account}-未配置或已执行-{zd_opt_key}，当前跳过')

            err_status = False
            break
        except Exception as e:
            err_msg = f'当前第 {idx + 1} 次执行异常: {str(e)}'
            GLV_LOG.p().error(err_msg)
            if "object has no attribute 'cursor'" in err_msg:
                GLV_LOG.p().warning('检测到数据库连接 cursor 异常，终止重试')
                break

    if err_status:
        raise ValueError(err_msg)
    return _zd_result

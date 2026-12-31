'''
信鸽 RPA 子流程统一调度与异常重试入口
'''
from zbot.by import GLV_Z, GLV_LOG
from a8509353705923231744.message_module import dete_exec_msg_sub, save_msg


def start(account='', shop_name='', data_range='全部', app_process='', shop_num='', p_config=None):
    '''
    按账号配置的 app_process 依次调度各业务子流程，支持整体异常重试
    @param account: 当前登录账号
    @param shop_name: 当前店铺名称
    @param data_range: 数据范围
    @param app_process: 逗号分隔的待执行流程中文 KEY 列表
    @param shop_num: 商户编号 / 店铺 ID（可选透传）
    @param p_config: 当前账号扩展配置字典（可选透传）
    @return: bool 所有应执行子流程是否全部成功
    '''
    err_status = True
    err_msg = None
    retry = int(GLV_Z.get('_glv_retry', 2))
    start_date = GLV_Z['_glv_E_开始日期']
    end_date = GLV_Z['_glv_E_结束日期']
    shop_unique_tag = f'{account}-{shop_name}'

    for idx in range(max(1, retry)):
        _zd_result = True
        try:
            # 在此处按标准 dete_exec_msg_sub + save_msg 幂等块顺序追加各业务子流程调度（日志使用已导入的 GLV_LOG.p().info）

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

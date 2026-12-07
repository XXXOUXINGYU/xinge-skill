'''
信鸽 RPA 应用全局配置与日志初始化入口
'''
import zbot.log
from zbot.by import GLV_Z


def config(pm=None):
    '''
    初始化全局日志与默认运行参数
    @param pm: sys.argv 命令行参数列表（pm[2] 为信鸽执行器传入的 executeId）
    '''
    zbot.log.init_log(pm if pm is not None else [])

    # 本地默认下载根目录与子流程重试次数（生产运行时可被 paramItal 下发参数覆盖）
    GLV_Z.setdefault('_glv_directory', r'C:\RPA下载')
    GLV_Z.setdefault('_glv_retry', 2)

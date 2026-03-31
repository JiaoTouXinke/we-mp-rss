from core.models.article import Article,DATA_STATUS
import core.db as db
from tools.fix import fix_html
from core.wait import Wait
from core.wx.base import WxGather
from time import sleep
from core.print import print_success,print_error
import random
from driver.wxarticle import Web
import json
from datetime import datetime
from core.models.feed import Feed
DB=db.Db(tag="内容修正")


def _load_extinfo(article: Article) -> dict:
    if not article.extinfo:
        return {}
    try:
        data = json.loads(article.extinfo)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_extinfo(article: Article, extinfo: dict) -> None:
    article.extinfo = json.dumps(extinfo, ensure_ascii=False)


def _retry_disabled(article: Article) -> bool:
    extinfo = _load_extinfo(article)
    return bool(extinfo.get("content_retry_disabled"))


def _mark_retry_disabled(article: Article, reason: str) -> None:
    extinfo = _load_extinfo(article)
    extinfo["content_retry_disabled"] = True
    extinfo["content_retry_reason"] = reason
    extinfo["content_retry_disabled_at"] = datetime.now().isoformat(timespec="seconds")
    _save_extinfo(article, extinfo)


def _clear_retry_disabled(article: Article) -> None:
    extinfo = _load_extinfo(article)
    changed = False
    for key in ("content_retry_disabled", "content_retry_reason", "content_retry_disabled_at"):
        if key in extinfo:
            extinfo.pop(key, None)
            changed = True
    if changed:
        _save_extinfo(article, extinfo)


def fetch_articles_without_content():
    """
    查询content为空的文章，调用微信内容提取方法获取内容并更新数据库
    使用 FETCHING 状态锁定，防止多节点同时获取相同数据
    """
    session = DB.get_session()
    ga=WxGather().Model()
    try:
        # 查询content为空且未被锁定的文章，只取最近N天
        from sqlalchemy import or_
        import time
        days = int(cfg.get("gather.content_days", 3))
        since_ts = int(time.time()) - days * 86400
        candidates = session.query(Article).join(
            Feed, Article.mp_id == Feed.id
        ).filter(
            or_(Article.content.is_(None), Article.content == ""),
            Article.status != DATA_STATUS.FETCHING,  # 排除正在获取的文章
            Article.status != DATA_STATUS.DELETED,
            Article.publish_time >= since_ts,         # 只取最近N天的文章
            Feed.status == 1
        ).limit(50).all()
        articles = [article for article in candidates if not _retry_disabled(article)][:10]
        
        if not articles:
            print_warning("暂无需要获取内容的文章")
            return
        
        # 锁定文章状态，防止其他节点获取
        article_ids = [a.id for a in articles]
        session.query(Article).filter(Article.id.in_(article_ids)).update(
            {Article.status: DATA_STATUS.FETCHING},
            synchronize_session=False
        )
        session.commit()
        
        for article in articles:
            try:
                # 构建URL
                if article.url:
                    url = article.url
                else:
                    url = f"https://mp.weixin.qq.com/s/{article.id}"
                
                print(f"正在处理文章: {article.title}, URL: {url}")
                
                # 获取内容
                if cfg.get("gather.content_mode","web"):
                    article_info = Web.get_article_content(url)
                    content = article_info.get("content")
                    error_code = article_info.get("error_code", "")
                else:
                    article_info = {}
                    content = ga.content_extract(url)
                    error_code = ""
                if content:
                    # 更新内容
                    article.content = content
                    article.content_html =fix_html(content)
                    _clear_retry_disabled(article)
                    if  content=="DELETED":
                        print_error(f"获取文章 {article.title} 内容已被发布者删除")
                        article.status = DATA_STATUS.DELETED
                    else:
                        article.status = DATA_STATUS.ACTIVE  # 恢复正常状态
                    session.commit()
                    print_success(f"成功更新文章 {article.title} 的内容")
                else:
                    # 环境异常时禁用自动重试，避免持续触发微信风控
                    if error_code == "ENV_EXCEPTION":
                        _mark_retry_disabled(article, "ENV_EXCEPTION")
                        article.status = DATA_STATUS.ACTIVE
                        session.commit()
                        print_error(f"获取文章 {article.title} 命中环境异常，已禁用自动重试")
                    else:
                        # 获取失败，恢复状态以便后续重试
                        article.status = DATA_STATUS.ACTIVE
                        session.commit()
                        print_error(f"获取文章 {article.title} 内容失败")
                wait_min = int(cfg.get("gather.article_wait_min", 15))
                wait_max = int(cfg.get("gather.article_wait_max", 30))
                Wait(min=wait_min, max=wait_max, tips=f"修正 {article.title}... 完成")
            except Exception as e:
                # 单篇文章处理失败，恢复状态
                article.status = DATA_STATUS.ACTIVE
                session.commit()
                print_error(f"处理文章 {article.title} 时发生错误: {e}")
    except Exception as e:
        print(f"处理过程中发生错误: {e}")
from core.task import TaskScheduler
from core.queue import TaskQueueManager
scheduler=TaskScheduler()
task_queue=TaskQueueManager()
task_queue.run_task_background()
from core.config import cfg
from core.print import print_success,print_warning
def start_sync_content():
    """
    根据配置自动启动文章内容同步任务
    
    功能：
    - 检查是否启用了自动同步功能
    - 根据配置的间隔时间设置定时任务
    - 清除现有任务队列和调度器中的所有作业
    - 添加新的定时同步任务并启动调度器
    
    Args:
        无显式参数，从配置中读取以下设置：
        - gather.content_auto_check: 是否启用自动同步功能
        - gather.content_auto_interval: 同步间隔时间（分钟）
    
    Returns:
        None
    
    Raises:
        无显式异常抛出，但内部可能打印警告或成功信息
    """
    if not cfg.get("gather.content_auto_check",False):
        print_warning("自动检查并同步文章内容功能未启用")
        return
    interval=int(cfg.get("gather.content_auto_interval",10)) # 每隔多少分钟
    cron_exp=f"*/{interval} * * * *"
    task_queue.clear_queue()
    scheduler.clear_all_jobs()
    def do_sync():
        task_queue.add_task(fetch_articles_without_content)
    job_id=scheduler.add_cron_job(do_sync,cron_expr=cron_exp)
    print_success(f"已添自动同步文章内容任务: {job_id}")
    scheduler.start()
if __name__ == "__main__":
    fetch_articles_without_content()

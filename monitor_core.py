"""
闲鱼监控核心模块
负责商品数据获取、解析和处理
"""

import asyncio
import hashlib
import re
import time
from datetime import datetime
from typing import Dict, List, Optional, Any

import aiohttp
from astrbot.api import logger


class XianyuMonitorCore:
    """闲鱼监控核心类"""
    
    def __init__(self):
        self.API_URL = "https://h5api.m.goofish.com/h5/mtop.taobao.idlemtopsearch.pc.search/1.0/"
        self.APP_KEY = "34839810"
        self.USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36 Edg/134.0.0.0"
        self.SUPPORTED_IMAGE_FORMATS = ['jpg', 'jpeg', 'png', 'gif', 'bmp']
        
        # 用于存储cookie和token
        self.cookie = ""
        self.token = ""
    
    def set_cookie(self, cookie: str):
        """设置Cookie并提取token"""
        self.cookie = cookie
        self.token = self._extract_token(cookie)
    
    def _extract_token(self, cookie: str) -> str:
        """从cookie中提取token"""
        try:
            if "_m_h5_tk=" not in cookie:
                logger.warning("Cookie中缺少_m_h5_tk值")
                return ""
            
            start_idx = cookie.find("_m_h5_tk=") + len("_m_h5_tk=")
            end_idx = cookie.find(";", start_idx)
            if end_idx == -1:
                end_idx = len(cookie)
            
            m_h5_tk_value = cookie[start_idx:end_idx]
            return m_h5_tk_value.split('_')[0]
        except Exception as e:
            logger.error(f"提取Token失败: {e}")
            return ""
    
    async def fetch_items_for_keyword(self, keyword: str, keyword_config: Dict, pages: int) -> List[Dict]:
        """为特定关键词获取商品，应用其专属价格配置"""
        all_items = []
        
        for page in range(1, pages + 1):
            try:
                products = await self._fetch_products_by_page(keyword, page)
                if not products:
                    continue
                
                for product in products:
                    parsed = self._parse_product(product)
                    if not parsed:
                        continue
                    
                    # 应用关键词专属的价格筛选
                    if not self._is_item_in_keyword_price_range(parsed, keyword_config):
                        continue
                    
                    # 检查低价预警
                    if self._is_keyword_low_price_alert(parsed, keyword_config):
                        parsed['is_alert'] = True
                    
                    all_items.append(parsed)
                
                # 页面间延迟
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.error(f"获取关键词 {keyword} 第{page}页失败: {e}")
        
        return all_items
    
    async def _fetch_products_by_page(self, keyword: str, page: int = 1) -> Optional[List]:
        """按页获取商品（按时间排序）"""
        try:
            # 生成签名和请求参数
            sign, timestamp, request_data = self._generate_sign_with_sort_and_page(keyword, page)
            
            headers = {
                "cookie": self.cookie,
                "origin": "https://www.goofish.com",
                "referer": "https://www.goofish.com/",
                "user-agent": self.USER_AGENT
            }
            
            params = {
                "jsv": "2.7.2",
                "appKey": self.APP_KEY,
                "t": timestamp,
                "sign": sign,
                "v": "1.0",
                "type": "originaljson",
                "accountSite": "xianyu",
                "dataType": "json",
                "timeout": "20000",
                "api": "mtop.taobao.idlemtopsearch.pc.search"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url=self.API_URL,
                    headers=headers,
                    params=params,
                    data={"data": request_data},
                    timeout=aiohttp.ClientTimeout(total=15)
                ) as response:
                    response.raise_for_status()
                    result = await response.json()
                    
                    # 检查Token是否过期
                    if "ret" in result and "FAIL_SYS_TOKEN_EXOIRED" in str(result["ret"]):
                        logger.error("Token已过期，请更新Cookie")
                        return None
                    
                    if "data" in result and "resultList" in result["data"]:
                        return result["data"]["resultList"]
                    else:
                        logger.warning(f"第{page}页响应数据格式异常")
                        return None
        
        except Exception as e:
            logger.error(f"第{page}页请求失败: {str(e)}")
            return None
    
    def _generate_sign_with_sort_and_page(self, keyword: str, page: int):
        """生成带排序和页数的签名 - 按发布时间排序"""
        timestamp = int(time.time() * 1000)
        
        # 构建请求数据 - 添加时间排序和页数
        request_data = (
            f'{{"pageNumber":{page},"keyword":"{keyword}","fromFilter":false,'
            f'"rowsPerPage":30,"sortValue":"gmtCreate","sortField":"DESC","customDistance":"",'
            f'"gps":"","propValueStr":"","customGps":"","searchReqFromPage":"pcSearch",'
            f'"extraFilterValue":"","userPositionJson":""}}'
        )
        
        # 构建签名原始字符串
        sign_str = f"{self.token}&{timestamp}&{self.APP_KEY}&{request_data}"
        
        # 计算MD5签名
        md5 = hashlib.md5()
        md5.update(sign_str.encode("utf-8"))
        sign = md5.hexdigest()
        
        return sign, timestamp, request_data
    
    def _parse_product(self, product: Dict) -> Optional[Dict]:
        """解析商品数据"""
        try:
            item_data = product["data"]["item"]["main"]["exContent"]
            click_params = product["data"]["item"]["main"]["clickParam"]["args"]
            
            # 提取基本信息
            pic_url = item_data.get("picUrl", "") or click_params.get("picUrl", "无图片链接")
            user_name = item_data.get("userNick", "未知用户").strip()
            title = item_data.get("title", "").strip()
            post_fee = click_params.get("tagname", "不包邮")
            description = f"{post_fee} +++ {title}"
            item_id = item_data.get("itemId", "")
            product_url = f"https://www.goofish.com/item?id={item_id}"
            price = click_params.get("price", "未知")
            area = item_data.get("area", "未知地区").strip()
            
            # 提取多图片
            all_images = [pic_url] if pic_url != "无图片链接" else []
            
            # 提取更多图片
            try:
                full_item = product["data"]["item"]
                found_urls = self._extract_image_urls(full_item)
                for url in found_urls:
                    if url and url not in all_images and ('http' in url or '//' in url):
                        if not any(exclude in url.lower() for exclude in ['avatar', 'icon', 'logo']):
                            all_images.append(url)
            except Exception:
                pass
            
            return {
                "user_name": user_name,
                "title": title,
                "description": description,
                "url": product_url,
                "price": price,
                "area": area,
                "pic_url": pic_url,
                "item_id": item_id,
                "all_images": all_images,
                "found_time": datetime.now()
            }
        
        except Exception as e:
            logger.error(f"商品解析失败: {str(e)}")
            return None
    
    def _extract_image_urls(self, data: Any, found_urls: set = None) -> set:
        """递归提取图片URL"""
        if found_urls is None:
            found_urls = set()
        
        if isinstance(data, dict):
            for key, value in data.items():
                if any(keyword in key.lower() for keyword in ['pic', 'img', 'image', 'photo']):
                    if isinstance(value, str) and ('http' in value or '//' in value):
                        found_urls.add(value)
                    elif isinstance(value, list):
                        for item in value:
                            if isinstance(item, str) and ('http' in item or '//' in item):
                                found_urls.add(item)
                            elif isinstance(item, dict) and 'url' in item:
                                found_urls.add(item['url'])
                else:
                    self._extract_image_urls(value, found_urls)
        elif isinstance(data, list):
            for item in data:
                self._extract_image_urls(item, found_urls)
        
        return found_urls
    
    def _is_item_in_keyword_price_range(self, item: Dict, keyword_config: Dict) -> bool:
        """检查商品是否在关键词的价格区间内"""
        price = self._parse_price(item['price'])
        if price <= 0:
            return False
        
        price_range = keyword_config.get('price_range')
        if not price_range:
            return True
        
        min_price, max_price = price_range
        return min_price <= price <= max_price
    
    def _is_keyword_low_price_alert(self, item: Dict, keyword_config: Dict) -> bool:
        """检查是否触发关键词的低价预警"""
        alert_price = keyword_config.get('alert_price')
        if not alert_price:
            return False
        
        price = self._parse_price(item['price'])
        return price > 0 and price <= alert_price
    
    def _parse_price(self, price_str: str) -> float:
        """解析价格"""
        try:
            price_clean = re.sub(r'[^\d.]', '', str(price_str))
            return float(price_clean) if price_clean else 0
        except:
            return 0
    
    async def download_image(self, pic_url: str, item_id: str, image_dir: str, img_index: int = 0) -> Optional[str]:
        """下载图片"""
        try:
            if pic_url == "无图片链接":
                return None
            
            if not pic_url.startswith(('http://', 'https://')):
                pic_url = f"http:{pic_url}" if pic_url.startswith('//') else f"https://{pic_url}"
            
            file_ext = pic_url.split(".")[-1].split("?")[0].lower()
            if file_ext not in self.SUPPORTED_IMAGE_FORMATS:
                file_ext = "jpg"
            
            if img_index == 0:
                file_name = f"{image_dir}/{item_id}.{file_ext}"
            else:
                file_name = f"{image_dir}/{item_id}_{img_index}.{file_ext}"
            
            # 检查文件是否已存在
            import os
            if os.path.exists(file_name):
                return file_name
            
            headers = {"User-Agent": self.USER_AGENT}
            
            async with aiohttp.ClientSession() as session:
                async with session.get(pic_url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                    response.raise_for_status()
                    
                    with open(file_name, "wb") as f:
                        f.write(await response.read())
            
            return file_name
        
        except Exception as e:
            logger.error(f"下载图片失败 {pic_url}: {e}")
            return None
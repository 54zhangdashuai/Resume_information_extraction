import re

class PrivacyScrubber:
    def __init__(self):
        # 1. Email Regex
        self.email_pattern = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', re.IGNORECASE)
        
        # 2. Mobile Phone (CN)
        # Matches: 13812345678, 138-1234-5678, 138 1234 5678
        # Lookbehind/ahead ensures we don't match parts of longer numbers
        self.mobile_pattern = re.compile(r'(?<!\d)(?:(?:\+?86)|(?:86))?[\s-]?(1[3-9]\d{1}[-\s]?\d{4}[-\s]?\d{4})(?!\d)')
        
        # 3. URL
        # Matches http/https or www.
        self.url_pattern = re.compile(r'(https?://\S+|www\.\S+)', re.IGNORECASE)
        
        # 4. ID Card (CN) - 18 digits or 17 digits + X
        self.id_card_pattern = re.compile(r'(?<!\d)\d{17}[\dXx](?!\d)')

        # 5. WeChat / QQ (Context based)
        # Matches "微信: abcd" or "wx: abcd"
        # We capture the label and the value
        self.wechat_pattern = re.compile(r'(微信|wechat|wx|qq)[\s:：]*([a-zA-Z0-9_-]+)', re.IGNORECASE)

    def scrub(self, text: str) -> str:
        if not text:
            return ""

        scrubbed_text = text

        # Replace Emails
        scrubbed_text = self.email_pattern.sub('[EMAIL_HIDDEN]', scrubbed_text)

        # Replace URLs
        # Note: sometimes URLs contain personal info
        scrubbed_text = self.url_pattern.sub('[URL_HIDDEN]', scrubbed_text)

        # Replace ID Cards
        scrubbed_text = self.id_card_pattern.sub('[ID_CARD_HIDDEN]', scrubbed_text)

        # Replace Mobile Numbers
        # We use a lambda to only replace the number part if it looks like a mobile number
        # But for simplicity and privacy safety, we replace all matches
        scrubbed_text = self.mobile_pattern.sub('[PHONE_HIDDEN]', scrubbed_text)

        # Replace WeChat/QQ
        # For these, we want to keep the label "微信" but hide the value
        def replace_wechat(match):
            label = match.group(1)
            # If the value is purely digits and short (like a year 2020), maybe skip?
            # But QQ is digits. WeChat is alphanumeric.
            # To be safe, we redact it.
            return f'{label}: [HANDLE_HIDDEN]'
        
        scrubbed_text = self.wechat_pattern.sub(replace_wechat, scrubbed_text)

        return scrubbed_text

    def scrub_with_mapping(self, text: str) -> tuple[str, dict]:
        """
        Scrubs text with UNIQUE placeholders and returns a mapping to restore them.
        Returns: (scrubbed_text, {placeholder: real_value})
        """
        if not text:
            return "", {}
            
        mapping = {}
        scrubbed_text = text
        
        # Helper to replace and record
        def replace_and_map(match, prefix):
            val = match.group(0)
            # Create a unique key
            key = f"__{prefix}_{len(mapping)}__" 
            mapping[key] = val
            return key

        # 1. Emails
        scrubbed_text = self.email_pattern.sub(lambda m: replace_and_map(m, "EMAIL"), scrubbed_text)
        
        # 2. URLs (Skip for now or handle similarly? User focused on contact info)
        # Let's handle them to be safe
        scrubbed_text = self.url_pattern.sub(lambda m: replace_and_map(m, "URL"), scrubbed_text)
        
        # 3. ID Cards
        scrubbed_text = self.id_card_pattern.sub(lambda m: replace_and_map(m, "IDCARD"), scrubbed_text)
        
        # 4. Mobile Phones
        scrubbed_text = self.mobile_pattern.sub(lambda m: replace_and_map(m, "PHONE"), scrubbed_text)
        
        # 5. WeChat
        def replace_wechat_map(match):
            full_str = match.group(0)
            label = match.group(1)
            val = match.group(2)
            key = f"__{label.upper()}_{len(mapping)}__"
            mapping[key] = val # Store just the value? Or the whole thing?
            # Let's replace just the value part to keep context "微信: __WX_0__"
            # But regex sub replaces the whole match. 
            # So we map the whole string "微信: abc" -> "__WX_0__"
            # And mapping["__WX_0__"] = "微信: abc"
            mapping[key] = full_str
            return key
            
        scrubbed_text = self.wechat_pattern.sub(replace_wechat_map, scrubbed_text)
        
        return scrubbed_text, mapping

if __name__ == "__main__":
    # Test cases
    scrubber = PrivacyScrubber()
    
    test_text = """
    张三
    电话：13812345678
    手机: +86 139-8765-4321
    邮箱：zhangsan@example.com
    个人主页：https://zhangsan.dev
    微信：zhangsan_wx
    WeChat: my_wechat_123
    QQ: 123456789
    身份证：11010119900101123X
    项目经历：
    2020-2021年，参与了...
    """
    
    print("Original:")
    print(test_text)
    print("-" * 20)
    print("Scrubbed:")
    print(scrubber.scrub(test_text))

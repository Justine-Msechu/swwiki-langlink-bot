# Pywikibot settings for the swwiki language-link bot.
# Replace JINA_LAKO with your Wikipedia username.

family = 'wikipedia'
mylang = 'sw'

usernames['wikipedia']['sw'] = 'MsechuBot'
usernames['wikipedia']['en'] = 'MsechuBot'
usernames['wikidata']['wikidata'] = 'MsechuBot'

# Bot password: create it at
# https://www.wikidata.org/wiki/Special:BotPasswords
# and save it in the file "user-password.py" (see README).
password_file = 'user-password.py'

# Be gentle with the servers.
put_throttle = 10
write_maxlag = 5
max_retries = 200
retry_max = 300
socket_timeout = (30, 120)
verbose_output = False

# Эмулятор сигналов Iris CM Callback API



# Установка 

## Windows
```shell
# Создаем папку, открываем в этой папке командную строку (shift + ПКМ)
py -m venv env
env\Scripts\activate.bat
pip install https://github.com/vkbottle/vkbottle/archive/refs/heads/v3.x.zip
pip install https://github.com/S1S13AF7/iris_cm_api_emulator/archive/master.zip
```

# Настройка
Создайте файл `config.ini` (скопируйте его из файла [config.ini.example](https://github.com/lordralinc/iris_cm_api_emulator/blob/master/config.ini.example)), укажите токен группы в поле `token`

При первом запуске автоматически создается `conf.json` с настройками прокси<br/>(включая проверку доступности перед стартом и автоотключение при сбое):
```json
{
	"proxy_url": "http://127.0.0.1:18080",
	"use_proxy": true
}
```

# Запуск
```shell
# Открываем в созданной папке командную строку (shift + ПКМ)
env\Scripts\activate.bat
py -m iris_cm_api
```

# Обновление 
```shell
# Открываем в созданной папке командную строку (shift + ПКМ)
env\Scripts\activate.bat
pip install https://github.com/vkbottle/vkbottle/archive/refs/heads/v3.x.zip --upgrade
pip install https://github.com/S1S13AF7/iris_cm_api_emulator/archive/master.zip --upgrade
```


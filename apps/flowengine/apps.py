from django.apps import AppConfig


class FlowEngineConfig(AppConfig):
    name = "apps.flowengine"

    def ready(self):
        from django.conf import settings
        from django.utils.module_loading import import_string

        for adapter in settings.FLOWENGINE_ADAPTERS:
            import_string(adapter)()

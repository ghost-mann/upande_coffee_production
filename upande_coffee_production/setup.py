def after_install():
	from upande_coffee_production.coffee_nursery.nursery import ensure_settings
	from upande_coffee_production.desk import ensure_desktop_icon

	ensure_settings()
	ensure_desktop_icon()

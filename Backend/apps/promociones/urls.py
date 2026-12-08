from django.urls import path

from .views import (
    BloquearEmpresaLiveAdminView,
    DarDeBajaLiveAdminView,
    DetalleLiveView,
    EditarEliminarMiLiveView,
    EditarEliminarMiPromocionView,
    EditarEliminarPromocionAdminView,
    GrabacionMiLiveView,
    ListaCrearComentariosLiveView,
    ListaCrearMisLivesView,
    ListaCrearMisPromocionesView,
    ListaLivesAdminView,
    ListaLivesPublicoView,
    ListaPromocionesAdminView,
    ListaResumenEmpresasPromocionesAdminView,
    SubirGrabacionMiLiveView,
)
from .combos import (
    DetalleComboPublicoView,
    EditarEliminarComboAdminView,
    EditarEliminarMiComboView,
    ListaCombosAdminView,
    ListaCombosPublicoView,
    ListaCrearMisCombosView,
    ValidarSeleccionComboView,
)

urlpatterns = [
    # CU16: promociones y descuentos (SuperAdmin/Admin de soporte)
    path('admin/resumen-empresas/', ListaResumenEmpresasPromocionesAdminView.as_view(), name='admin-resumen-empresas-promociones'),
    path('admin/promociones/', ListaPromocionesAdminView.as_view(), name='admin-promociones'),
    path('admin/promociones/<int:promocion_id>/', EditarEliminarPromocionAdminView.as_view(), name='admin-promocion-detalle'),

    # CU16: autogestión — la empresa (dueño o empleado con permiso) sobre las suyas
    path('mis-promociones/', ListaCrearMisPromocionesView.as_view(), name='mis-promociones'),
    path('mis-promociones/<int:promocion_id>/', EditarEliminarMiPromocionView.as_view(), name='mi-promocion-detalle'),

    # CU17: live commerce — público (botón "LIVE")
    path('lives/', ListaLivesPublicoView.as_view(), name='lives-publico'),
    path('lives/<int:pk>/', DetalleLiveView.as_view(), name='live-detalle-publico'),
    path('lives/<int:live_id>/comentarios/', ListaCrearComentariosLiveView.as_view(), name='live-comentarios'),

    # CU17: autogestión — la empresa emite sus propios lives
    path('mis-lives/', ListaCrearMisLivesView.as_view(), name='mis-lives'),
    path('mis-lives/<int:live_id>/', EditarEliminarMiLiveView.as_view(), name='mi-live-detalle'),
    path('mis-lives/<int:live_id>/grabacion/', GrabacionMiLiveView.as_view(), name='mi-live-grabacion'),
    path('mis-lives/<int:live_id>/subir-grabacion/', SubirGrabacionMiLiveView.as_view(), name='mi-live-subir-grabacion'),

    # CU17: SuperAdmin/Admin de soporte
    path('admin/lives/', ListaLivesAdminView.as_view(), name='admin-lives'),
    path('admin/lives/<int:live_id>/dar-de-baja/', DarDeBajaLiveAdminView.as_view(), name='admin-live-dar-de-baja'),
    path('admin/empresas/<int:empresa_id>/bloquear-live/', BloquearEmpresaLiveAdminView.as_view(), name='admin-empresa-bloquear-live'),

    # CU31: Armar Combos (público, empresa y admin)
    path('combos/', ListaCombosPublicoView.as_view(), name='combos-publico'),
    path('combos/<int:pk>/', DetalleComboPublicoView.as_view(), name='combo-detalle-publico'),
    path('combos/<int:pk>/validar-seleccion/', ValidarSeleccionComboView.as_view(), name='combo-validar-seleccion'),
    path('mis-combos/', ListaCrearMisCombosView.as_view(), name='mis-combos'),
    path('mis-combos/<int:combo_id>/', EditarEliminarMiComboView.as_view(), name='mi-combo-detalle'),
    path('admin/combos/', ListaCombosAdminView.as_view(), name='admin-combos'),
    path('admin/combos/<int:combo_id>/', EditarEliminarComboAdminView.as_view(), name='admin-combo-detalle'),
]

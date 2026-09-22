import 'auth/servicio_auth.dart';
import 'data/api.dart';
import 'data/datos_usuario.dart';
import 'data/repositorio.dart';
import 'data/sincronizador.dart';
import 'logic/mantenimiento.dart';
import 'models/plan.dart';
import 'models/usuario.dart';
import 'push/servicio_push.dart';
import 'ubicacion/servicio_ubicacion.dart';

/// Todo lo que las pantallas necesitan, creado una vez en main().
class Servicios {
  final Repositorio repo;
  final DatosUsuario datos;
  final ServicioAuth auth;
  final ServicioPush push;
  final ServicioUbicacion ubicacion;
  final Sincronizador sync;

  Servicios({
    required this.repo,
    required this.datos,
    required this.auth,
    required this.push,
    ServicioUbicacion? ubicacion,
  })  : ubicacion = ubicacion ?? ServicioUbicacionGeolocator(),
        sync = Sincronizador(datos: datos, api: repo.api, auth: auth);

  ApiCliente get api => repo.api;

  /// Plan + estado de mantenimiento de un vehículo guardado, con su historial.
  Future<({Plan? plan, List<Evaluacion> evaluaciones})> evaluarVehiculo(Vehiculo v) async {
    Plan? plan;
    if (v.planCodigo != null) {
      try {
        plan = await repo.planPorCodigo(v.planCodigo!);
      } on ApiError {
        plan = null; // sin conexión y sin el plan local: se muestra el vehículo sin cálculo
      }
    }
    if (plan == null) return (plan: null, evaluaciones: <Evaluacion>[]);
    final historial = await datos.historial(v.id);
    return (plan: plan, evaluaciones: calcularPlan(plan, v.kmActual, usoSevero: v.usoSevero, historial: historial));
  }
}

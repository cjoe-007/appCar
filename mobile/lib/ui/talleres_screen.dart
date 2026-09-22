import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:url_launcher/url_launcher.dart';

import '../data/api.dart';
import '../models/taller.dart';
import '../servicios.dart';
import '../ubicacion/servicio_ubicacion.dart';
import 'formato.dart' as fmt;

/// Teselas del mapa. Las de openstreetmap.org sirven para desarrollo y poco tráfico; en producción con muchos
/// usuarios conviene un proveedor (MapTiler, Stadia, etc.): --dart-define=TILES_URL=https://…/{z}/{x}/{y}.png
const tilesUrl = String.fromEnvironment('TILES_URL', defaultValue: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png');

/// Centro por defecto si no hay permiso de ubicación: Quito.
const centroPorDefecto = LatLng(-0.1807, -78.4678);

class TalleresScreen extends StatefulWidget {
  final Servicios servicios;

  /// false en pruebas: no descarga teselas.
  final bool mostrarTeselas;

  const TalleresScreen({super.key, required this.servicios, this.mostrarTeselas = true});

  @override
  State<TalleresScreen> createState() => _TalleresScreenState();
}

class _TalleresScreenState extends State<TalleresScreen> {
  final _mapa = MapController();
  LatLng? _usuario;
  LatLng _centroBusqueda = centroPorDefecto;
  LatLng _centroMapa = centroPorDefecto;
  double _radioKm = 5;
  RespuestaTalleres? _respuesta;
  String? _aviso;
  String? _error;
  bool _cargando = true;
  String? _seleccionado;

  @override
  void initState() {
    super.initState();
    _iniciar();
  }

  Future<void> _iniciar() async {
    final r = await widget.servicios.ubicacion.obtener();
    if (!mounted) return;
    if (r.estado == EstadoUbicacion.ok) {
      _usuario = LatLng(r.lat!, r.lon!);
      _centroMapa = _usuario!;
      _moverMapa(_usuario!);
    } else {
      _aviso = r.mensaje;
    }
    await _buscar(_centroMapa);
  }

  void _moverMapa(LatLng punto, [double zoom = 14]) {
    try {
      _mapa.move(punto, zoom);
    } catch (_) {
      // El mapa todavía no está listo: se usa como centro inicial al construirse.
    }
  }

  Future<void> _buscar(LatLng centro) async {
    setState(() {
      _cargando = true;
      _error = null;
      _centroBusqueda = centro;
    });
    try {
      final r = await widget.servicios.api.talleres(centro.latitude, centro.longitude, radioKm: _radioKm);
      if (mounted) setState(() => _respuesta = r);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.mensaje);
    } finally {
      if (mounted) setState(() => _cargando = false);
    }
  }

  bool get _movidoLejos =>
      const Distance().as(LengthUnit.Meter, _centroMapa, _centroBusqueda) > _radioKm * 1000 / 3;

  void _seleccionar(Taller t, {bool mover = true}) {
    setState(() => _seleccionado = t.id);
    if (mover) _moverMapa(LatLng(t.lat, t.lon), 16);
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (_) => _DetalleTaller(taller: t),
    );
  }

  @override
  Widget build(BuildContext context) {
    final talleres = _respuesta?.talleres ?? const <Taller>[];
    return Scaffold(
      appBar: AppBar(
        title: const Text('Talleres cercanos'),
        actions: [
          PopupMenuButton<double>(
            tooltip: 'Radio de búsqueda',
            icon: const Icon(Icons.tune),
            initialValue: _radioKm,
            onSelected: (km) {
              setState(() => _radioKm = km);
              _buscar(_centroMapa);
            },
            itemBuilder: (_) => [
              for (final km in [2.0, 5.0, 10.0, 20.0]) PopupMenuItem(value: km, child: Text('Hasta ${km.round()} km')),
            ],
          ),
        ],
      ),
      body: Column(
        children: [
          if (_aviso != null) _Banner(texto: _aviso!, onCerrar: () => setState(() => _aviso = null)),
          if (_respuesta != null && !_respuesta!.osmDisponible)
            const _Banner(texto: 'El mapa comunitario no respondió: se muestran solo talleres aliados. Intenta más tarde.'),
          Expanded(flex: 5, child: _construirMapa(talleres)),
          Expanded(flex: 4, child: _construirLista(talleres)),
        ],
      ),
    );
  }

  Widget _construirMapa(List<Taller> talleres) {
    final esquema = Theme.of(context).colorScheme;
    return Stack(
      children: [
        FlutterMap(
          mapController: _mapa,
          options: MapOptions(
            initialCenter: _centroMapa,
            initialZoom: 14,
            minZoom: 4,
            maxZoom: 19,
            onPositionChanged: (camara, conGesto) {
              if (!conGesto) return;
              final antes = _movidoLejos;
              _centroMapa = camara.center;
              if (antes != _movidoLejos) setState(() {});
            },
          ),
          children: [
            if (widget.mostrarTeselas)
              TileLayer(urlTemplate: tilesUrl, userAgentPackageName: 'com.appcar.appcar', maxZoom: 19),
            MarkerLayer(markers: [
              for (final t in talleres.reversed) // los aliados (primeros) quedan dibujados encima
                Marker(
                  point: LatLng(t.lat, t.lon),
                  width: t.id == _seleccionado ? 48 : 36,
                  height: t.id == _seleccionado ? 48 : 36,
                  child: GestureDetector(
                    onTap: () => _seleccionar(t, mover: false),
                    child: Tooltip(
                      message: t.nombre,
                      child: Icon(
                        t.aliado ? Icons.stars : Icons.location_on,
                        color: t.aliado ? Colors.amber.shade800 : Colors.red.shade700,
                        size: t.id == _seleccionado ? 48 : 36,
                      ),
                    ),
                  ),
                ),
              if (_usuario != null)
                Marker(
                  point: _usuario!,
                  width: 22,
                  height: 22,
                  child: Container(
                    decoration: BoxDecoration(
                      color: esquema.primary,
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 3),
                    ),
                  ),
                ),
            ]),
            RichAttributionWidget(
              showFlutterMapAttribution: false,
              attributions: [
                TextSourceAttribution(
                  'Colaboradores de OpenStreetMap',
                  onTap: () => launchUrl(Uri.parse('https://www.openstreetmap.org/copyright')),
                ),
              ],
            ),
          ],
        ),
        if (_movidoLejos && !_cargando)
          Positioned(
            top: 12,
            left: 0,
            right: 0,
            child: Center(
              child: FilledButton.icon(
                onPressed: () => _buscar(_centroMapa),
                icon: const Icon(Icons.search),
                label: const Text('Buscar en esta zona'),
              ),
            ),
          ),
        if (_cargando) const Positioned(top: 0, left: 0, right: 0, child: LinearProgressIndicator()),
        if (_usuario != null)
          Positioned(
            right: 12,
            bottom: 36,
            child: FloatingActionButton.small(
              heroTag: 'mi-ubicacion',
              tooltip: 'Mi ubicación',
              onPressed: () => _moverMapa(_usuario!),
              child: const Icon(Icons.my_location),
            ),
          ),
      ],
    );
  }

  Widget _construirLista(List<Taller> talleres) {
    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(_error!, textAlign: TextAlign.center),
            TextButton(onPressed: () => _buscar(_centroBusqueda), child: const Text('Reintentar')),
          ]),
        ),
      );
    }
    if (_cargando && _respuesta == null) return const Center(child: CircularProgressIndicator());
    if (talleres.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text('No encontramos talleres a menos de ${_radioKm.round()} km. Prueba con un radio mayor.',
              textAlign: TextAlign.center),
        ),
      );
    }
    return ListView.separated(
      itemCount: talleres.length,
      separatorBuilder: (_, _) => const Divider(height: 1),
      itemBuilder: (context, i) {
        final t = talleres[i];
        return ListTile(
          selected: t.id == _seleccionado,
          leading: Icon(t.aliado ? Icons.stars : Icons.car_repair,
              color: t.aliado ? Colors.amber.shade800 : Theme.of(context).colorScheme.primary),
          title: Text(t.nombre),
          subtitle: Text([
            '${t.tipo} · ${fmt.distancia(t.distanciaM)}',
            ?t.direccion,
          ].join('\n')),
          isThreeLine: t.direccion != null,
          trailing: const Icon(Icons.chevron_right),
          onTap: () => _seleccionar(t),
        );
      },
    );
  }
}

class _Banner extends StatelessWidget {
  final String texto;
  final VoidCallback? onCerrar;
  const _Banner({required this.texto, this.onCerrar});

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.amber.shade100,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 8, 4, 8),
        child: Row(children: [
          const Icon(Icons.info_outline, size: 20),
          const SizedBox(width: 12),
          Expanded(child: Text(texto)),
          if (onCerrar != null) IconButton(icon: const Icon(Icons.close), onPressed: onCerrar, tooltip: 'Cerrar'),
        ]),
      ),
    );
  }
}

class _DetalleTaller extends StatelessWidget {
  final Taller taller;
  const _DetalleTaller({required this.taller});

  Future<void> _abrir(BuildContext context, Uri uri) async {
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('No se pudo abrir.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = taller;
    final telefono = t.telefono?.split(';').first.trim();
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(children: [
              if (t.aliado) Icon(Icons.stars, color: Colors.amber.shade800),
              if (t.aliado) const SizedBox(width: 8),
              Expanded(child: Text(t.nombre, style: Theme.of(context).textTheme.titleLarge)),
            ]),
            Text('${t.tipo} · a ${fmt.distancia(t.distanciaM)}'),
            const SizedBox(height: 12),
            if (t.notas != null) _Dato(icono: Icons.local_offer_outlined, texto: t.notas!),
            if (t.direccion != null) _Dato(icono: Icons.place_outlined, texto: t.direccion!),
            if (t.horario != null) _Dato(icono: Icons.schedule, texto: t.horario!),
            if (telefono != null) _Dato(icono: Icons.phone_outlined, texto: telefono),
            if (t.servicios.isNotEmpty) ...[
              const SizedBox(height: 4),
              Wrap(spacing: 6, runSpacing: 6, children: [
                for (final s in t.servicios) Chip(label: Text(s), visualDensity: VisualDensity.compact),
              ]),
            ],
            const SizedBox(height: 16),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                FilledButton.icon(
                  icon: const Icon(Icons.directions),
                  label: const Text('Cómo llegar'),
                  onPressed: () => _abrir(context,
                      Uri.parse('https://www.google.com/maps/dir/?api=1&destination=${t.lat},${t.lon}')),
                ),
                if (telefono != null)
                  OutlinedButton.icon(
                    icon: const Icon(Icons.call),
                    label: const Text('Llamar'),
                    onPressed: () => _abrir(context, Uri(scheme: 'tel', path: telefono.replaceAll(' ', ''))),
                  ),
                if (t.sitioWeb != null && t.sitioWeb!.startsWith('http'))
                  OutlinedButton.icon(
                    icon: const Icon(Icons.language),
                    label: const Text('Sitio web'),
                    onPressed: () => _abrir(context, Uri.parse(t.sitioWeb!)),
                  ),
              ],
            ),
            if (!t.aliado) ...[
              const SizedBox(height: 12),
              Text('Datos de OpenStreetMap. Pueden estar incompletos o desactualizados.',
                  style: Theme.of(context).textTheme.bodySmall),
            ],
          ],
        ),
      ),
    );
  }
}

class _Dato extends StatelessWidget {
  final IconData icono;
  final String texto;
  const _Dato({required this.icono, required this.texto});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icono, size: 20),
          const SizedBox(width: 10),
          Expanded(child: SelectableText(texto)),
        ]),
      );
}

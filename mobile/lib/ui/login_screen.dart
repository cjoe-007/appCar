import 'package:flutter/material.dart';

import '../auth/servicio_auth.dart';
import '../servicios.dart';

class LoginScreen extends StatefulWidget {
  final Servicios servicios;

  const LoginScreen({super.key, required this.servicios});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _clave = TextEditingController();
  bool _registro = false;
  bool _ocupado = false;
  bool _verClave = false;

  ServicioAuth get _auth => widget.servicios.auth;

  @override
  void dispose() {
    _email.dispose();
    _clave.dispose();
    super.dispose();
  }

  void _avisar(String m) => ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));

  Future<void> _enviar() async {
    if (!_form.currentState!.validate()) return;
    setState(() => _ocupado = true);
    try {
      if (_registro) {
        await _auth.registrarse(_email.text, _clave.text);
      } else {
        await _auth.entrar(_email.text, _clave.text);
      }
      widget.servicios.sync.enSegundoPlano();
      widget.servicios.push.registrar();
      if (mounted) Navigator.of(context).pop(true);
    } on ErrorAuth catch (e) {
      _avisar(e.mensaje);
    } finally {
      if (mounted) setState(() => _ocupado = false);
    }
  }

  Future<void> _olvideClave() async {
    if (!_email.text.contains('@')) {
      _avisar('Escribe tu correo primero.');
      return;
    }
    try {
      await _auth.restablecerClave(_email.text);
      _avisar('Te enviamos un correo para restablecer tu contraseña.');
    } on ErrorAuth catch (e) {
      _avisar(e.mensaje);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(_registro ? 'Crear cuenta' : 'Iniciar sesión')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            const Text('Tu cuenta guarda tus vehículos y su historial de mantenimientos, '
                'y te permite recibir recordatorios.'),
            const SizedBox(height: 16),
            TextFormField(
              controller: _email,
              keyboardType: TextInputType.emailAddress,
              autofillHints: const [AutofillHints.email],
              decoration: const InputDecoration(labelText: 'Correo', border: OutlineInputBorder()),
              validator: (v) => (v == null || !v.contains('@')) ? 'Correo inválido' : null,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _clave,
              obscureText: !_verClave,
              autofillHints: [_registro ? AutofillHints.newPassword : AutofillHints.password],
              decoration: InputDecoration(
                labelText: 'Contraseña',
                border: const OutlineInputBorder(),
                suffixIcon: IconButton(
                  icon: Icon(_verClave ? Icons.visibility_off : Icons.visibility),
                  onPressed: () => setState(() => _verClave = !_verClave),
                ),
              ),
              validator: (v) => (v == null || v.length < 6) ? 'Mínimo 6 caracteres' : null,
              onFieldSubmitted: (_) => _enviar(),
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _ocupado ? null : _enviar,
              child: _ocupado
                  ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : Text(_registro ? 'Crear cuenta' : 'Entrar'),
            ),
            TextButton(
              onPressed: _ocupado ? null : () => setState(() => _registro = !_registro),
              child: Text(_registro ? '¿Ya tienes cuenta? Inicia sesión' : '¿No tienes cuenta? Créala'),
            ),
            if (!_registro)
              TextButton(onPressed: _ocupado ? null : _olvideClave, child: const Text('Olvidé mi contraseña')),
            if (authModo == 'dev')
              const Padding(
                padding: EdgeInsets.only(top: 16),
                child: Text('Modo desarrollo: no se verifica la contraseña.', textAlign: TextAlign.center),
              ),
          ],
        ),
      ),
    );
  }
}

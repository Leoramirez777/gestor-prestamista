import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { login, register, requestPasswordReset, resetPassword } from '../api/auth';
import '../styles/Login.css';

function Login({ onLogin }) {
  const [isLoginMode, setIsLoginMode] = useState(true);
  const [isRecoveryMode, setIsRecoveryMode] = useState(false);
  const [resetToken, setResetToken] = useState(
    () => new URLSearchParams(window.location.search).get('reset_token')
  );
  const [formData, setFormData] = useState({
    username: '',
    password: '',
    nombre_completo: ''
  });
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const isResetMode = Boolean(resetToken);

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value
    });
    setError('');
    setSuccess('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (isResetMode) {
        if (formData.password !== confirmPassword) {
          setError('Las contraseñas no coinciden');
          return;
        }
        await resetPassword(resetToken, formData.password);
        setResetToken(null);
        setConfirmPassword('');
        setFormData({ username: '', password: '', nombre_completo: '' });
        navigate('/login', { replace: true });
        setSuccess('Contraseña restablecida. Ya puedes iniciar sesión.');
      } else if (isRecoveryMode) {
        await requestPasswordReset(formData.username);
        setSuccess('Si el correo está registrado, recibirás un enlace para restablecer la contraseña.');
      } else if (isLoginMode) {
        await login(formData.username, formData.password);
        onLogin();
        navigate('/');
      } else {
        if (!formData.nombre_completo) {
          setError('El nombre completo es requerido');
          setLoading(false);
          return;
        }
        await register(formData.username, formData.password, formData.nombre_completo);
        setIsLoginMode(true);
        setFormData({ username: '', password: '', nombre_completo: '' });
        setError('');
        alert('Usuario registrado exitosamente. Por favor inicia sesión.');
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Error en la autenticación');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-container">
      <div className="login-background"></div>
      <div className="login-card">
        <div className="login-header">
          <div className="login-icon">
            <span className="login-icon-emoji">💼</span>
          </div>
          <h1 className="login-title">T-Presto</h1>
          <p className="login-subtitle">
            {isResetMode
              ? 'Elige una nueva contraseña'
              : isRecoveryMode
                ? 'Recupera el acceso a tu cuenta'
                : isLoginMode
                  ? 'Inicia sesión para continuar'
                  : 'Crea tu cuenta'}
          </p>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          {error && (
            <div className="alert alert-danger" role="alert">
              <span className="emoji-icon me-2">❗</span>
              {error}
            </div>
          )}

          {success && (
            <div className="alert alert-success" role="status">
              {success}
            </div>
          )}

          {!isResetMode && (
            <div className="form-group">
              <label htmlFor="username">
                <span className="emoji-icon me-2">👤</span>
                {isRecoveryMode ? 'Correo electrónico' : 'Usuario o correo Gmail'}
              </label>
              <input
                type={isRecoveryMode ? 'email' : 'text'}
                className="form-control"
                id="username"
                name="username"
                value={formData.username}
                onChange={handleChange}
                required
                placeholder={isRecoveryMode ? 'Ingresa tu correo registrado' : 'Ingresa tu usuario o correo Gmail'}
                autoComplete={isRecoveryMode ? 'email' : 'username'}
              />
            </div>
          )}

          {!isLoginMode && !isRecoveryMode && !isResetMode && (
            <div className="form-group">
              <label htmlFor="nombre_completo">
                <span className="emoji-icon me-2">📝</span>
                Nombre Completo
              </label>
              <input
                type="text"
                className="form-control"
                id="nombre_completo"
                name="nombre_completo"
                value={formData.nombre_completo}
                onChange={handleChange}
                required={!isLoginMode}
                placeholder="Ingresa tu nombre completo"
              />
            </div>
          )}

          {!isRecoveryMode && (
            <div className="form-group">
              <label htmlFor="password">
                <span className="emoji-icon me-2">🔒</span>
                {isResetMode ? 'Nueva contraseña' : 'Contraseña'}
              </label>
              <input
                type="password"
                className="form-control"
                id="password"
                name="password"
                value={formData.password}
                onChange={handleChange}
                required
                minLength={isResetMode ? 8 : undefined}
                placeholder={isResetMode ? 'Ingresa la nueva contraseña' : 'Ingresa tu contraseña'}
                autoComplete={isResetMode || !isLoginMode ? 'new-password' : 'current-password'}
              />
            </div>
          )}

          {isResetMode && (
            <div className="form-group">
              <label htmlFor="confirmPassword">
                <span className="emoji-icon me-2">🔒</span>
                Confirmar nueva contraseña
              </label>
              <input
                type="password"
                className="form-control"
                id="confirmPassword"
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value);
                  setError('');
                }}
                required
                minLength={8}
                placeholder="Repite la nueva contraseña"
                autoComplete="new-password"
              />
            </div>
          )}

          <button
            type="submit" 
            className="btn btn-primary btn-login"
            disabled={loading}
          >
            {loading ? (
              <>
                <span className="spinner-border spinner-border-sm me-2" role="status"></span>
                {isResetMode
                  ? 'Restableciendo...'
                  : isRecoveryMode
                    ? 'Enviando enlace...'
                    : isLoginMode
                      ? 'Iniciando sesión...'
                      : 'Registrando...'}
              </>
            ) : (
              <>
                <span className="emoji-icon me-2">
                  {isResetMode ? '🔒' : isRecoveryMode ? '✉️' : isLoginMode ? '🔑' : '🆕'}
                </span>
                {isResetMode
                  ? 'Restablecer contraseña'
                  : isRecoveryMode
                    ? 'Enviar enlace'
                    : isLoginMode
                      ? 'Iniciar Sesión'
                      : 'Registrarse'}
              </>
            )}
          </button>
        </form>

        {!isResetMode && (
          <div className="login-footer">
            {isRecoveryMode ? (
              <button
                type="button"
                className="btn btn-link"
                onClick={() => {
                  setIsRecoveryMode(false);
                  setError('');
                  setSuccess('');
                }}
              >
                Volver a iniciar sesión
              </button>
            ) : (
              <>
                {isLoginMode && (
                  <button
                    type="button"
                    className="btn btn-link"
                    onClick={() => {
                      setIsRecoveryMode(true);
                      setError('');
                      setSuccess('');
                    }}
                  >
                    ¿Olvidaste tu contraseña?
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-link"
                  onClick={() => {
                    setIsLoginMode(!isLoginMode);
                    setError('');
                    setSuccess('');
                    setFormData({ username: '', password: '', nombre_completo: '' });
                  }}
                >
                  {isLoginMode
                    ? '¿No tienes cuenta? Regístrate aquí'
                    : '¿Ya tienes cuenta? Inicia sesión'}
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default Login;

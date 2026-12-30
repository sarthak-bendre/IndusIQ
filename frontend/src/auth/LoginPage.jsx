import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useLocation } from 'react-router';
import { z } from 'zod';

import Button from '../components/Button.jsx';
import ErrorMessage from '../components/ErrorMessage.jsx';
import FormField from '../components/FormField.jsx';
import { useAuth } from './authContext.js';
import ScribedBearing from './ScribedBearing.jsx';

const schema = z.object({
  email: z.string().trim().min(1, 'Enter your email'),
  password: z.string().min(1, 'Enter your password'),
});

export default function LoginPage() {
  const { user, logIn } = useAuth();
  const location = useLocation();
  const {
    register,
    handleSubmit,
    setError,
    resetField,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } });

  if (user) return <Navigate to={location.state?.from ?? '/'} replace />;

  async function submit(values) {
    try {
      await logIn(values);
    } catch (error) {
      resetField('password');
      const message = error.code === 'validation_error' ? 'Enter a valid email address.' : error.message;
      setError('root', { message });
    }
  }

  return (
    <div className="grid min-h-dvh grid-rows-[auto_1fr] md:grid-cols-[1.1fr_1fr] md:grid-rows-1">
      <div className="flex flex-col bg-layout px-4 py-3 text-white md:px-12 md:py-10">
        <p className="wide-heading text-xl md:text-3xl">IndusIQ</p>
        <div className="hidden flex-1 items-center justify-center md:flex">
          <ScribedBearing />
        </div>
      </div>
      <main className="flex items-center px-4 py-10 md:px-16">
        <form onSubmit={handleSubmit(submit)} noValidate className="w-full max-w-sm space-y-5">
          <h1 className="wide-heading text-3xl">Sign in</h1>
          <ErrorMessage>{errors.root?.message}</ErrorMessage>
          <FormField
            label="Email"
            type="email"
            autoComplete="username"
            error={errors.email}
            {...register('email')}
          />
          <FormField
            label="Password"
            type="password"
            autoComplete="current-password"
            error={errors.password}
            {...register('password')}
          />
          <Button type="submit" disabled={isSubmitting || user === undefined}>
            {isSubmitting ? 'Signing in' : 'Sign in'}
          </Button>
          <p className="border-t border-steel pt-5 text-ink-soft">
            Accounts are created by an administrator. If signing in fails for everyone, check the{' '}
            <Link to="/status" className="text-link">
              system status
            </Link>
            .
          </p>
        </form>
      </main>
    </div>
  );
}

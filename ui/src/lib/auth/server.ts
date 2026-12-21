import "server-only";

import { cookies } from 'next/headers';

import logger from '@/lib/logger';

import { getAuthProvider } from './config';
import type { LocalUser } from './types';

const OSS_TOKEN_COOKIE = 'dograh_auth_token';
const OSS_USER_COOKIE = 'dograh_auth_user';

export async function getServerUser(): Promise<LocalUser | null> {
  return getOSSUser();
}

export async function getServerAuthProvider(): Promise<string> {
  return getAuthProvider();
}

export async function getOSSToken(): Promise<string | null> {
  const cookieStore = await cookies();
  return cookieStore.get(OSS_TOKEN_COOKIE)?.value || null;
}

export async function getOSSUser(): Promise<LocalUser | null> {
  const cookieStore = await cookies();
  const userCookie = cookieStore.get(OSS_USER_COOKIE)?.value;

  if (userCookie) {
    try {
      const parsed = JSON.parse(userCookie);
      return {
        id: String(parsed.id),
        name: parsed.name || parsed.email || 'Local User',
        email: parsed.email,
        provider: 'local',
        organizationId:
          parsed.organizationId ||
          (parsed.organization_id ? String(parsed.organization_id) : undefined),
      };
    } catch (error) {
      logger.error('Error parsing user cookie:', error);
      return null;
    }
  }

  const token = cookieStore.get(OSS_TOKEN_COOKIE)?.value;
  if (token) {
    return {
      id: token,
      name: 'Local User',
      provider: 'local',
      organizationId: `org_${token}`,
    };
  }

  return null;
}

export async function getServerAccessToken(): Promise<string | null> {
  return await getOSSToken();
}

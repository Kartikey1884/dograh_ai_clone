export interface BaseUser {
  id: string;
  email?: string;
  name?: string;
  image?: string;
}

export interface LocalUser extends BaseUser {
  provider: 'local';
  organizationId?: string;
  displayName?: string;
  provider_id?: string;
}

export type AuthUser = LocalUser;

export interface AuthToken {
  accessToken: string;
  refreshToken?: string;
  expiresAt?: number;
}

export interface TeamPermission {
  id: string;
}

export type AuthProvider = 'local';

export interface AuthConfig {
  provider: AuthProvider;
  [key: string]: string | number | boolean;
}

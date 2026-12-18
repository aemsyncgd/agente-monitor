export interface TableColumn {
  key: string;
  label: string;
  align?: 'left' | 'right' | 'center';
  mono?: boolean;
  width?: string;
  render?: (row: Record<string, unknown>) => string;
}
